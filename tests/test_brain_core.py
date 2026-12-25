"""The brain's core: brain.db, what gets in, who did it, and how events become things and links."""

import os
import sqlite3
import time

import pytest

from bombadil.brain import actors, rules, words
from bombadil.brain import store as storemod
from bombadil.brain.ingest import Ingest, Who, fingerprint_url
from bombadil.brain.store import Store

TURN_CG = "/user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-turn-99-3-1727429990.scope"
YOU_CG = "/user.slice/user-1000.slice/session-1.scope"
FOOT = [[5, "nvim", "nvim notes.md"], [4, "bash", "bash"], [3, "foot", "foot"], [2, "Hyprland", "Hyprland"]]
CHROME = [[7, "chromium", "chromium --class=bombadil-browser"], [2, "Hyprland", "Hyprland"]]


@pytest.fixture
def brain(tmp_path):
    home = tmp_path / "home"
    (home / "Downloads").mkdir(parents=True)
    store = Store()
    return store, Ingest(store, str(home), xattrs=False), str(home)


def ev(op, path, t, cgroup=YOU_CG, chain=FOOT, **extra):
    return {"op": op, "path": path, "t": t, "uid": 1000, "comm": chain[0][1] if chain else "", "cgroup": cgroup,
            "chain": chain, **extra}


# -- store --

def test_store_keys_paths_and_search():
    s = Store()
    a = s.add("file", "", path="/h/lease-2026.pdf", touched=10)
    b = s.upsert_key("page", "url:https://x.org/", "Lease renewal 2026", url="https://x.org/")
    assert s.upsert_key("page", "url:https://x.org/") == b
    assert s.by_path("/h/lease-2026.pdf")["title"] == "lease-2026.pdf"
    assert {t["id"] for t in s.search("lease")} == {a, b}
    assert {t["id"] for t in s.search("le")} == {a, b}   # under three letters: the start of a name
    assert s.search("re") == []
    assert s.search("") == []


def test_store_live_paths_are_unique_but_history_stays():
    s = Store()
    a = s.add("file", "", path="/h/a")
    s.mark_deleted(a, 5)
    b = s.add("file", "", path="/h/a")
    assert s.by_path("/h/a")["id"] == b
    assert s.by_path("/h/zzz", deleted=True) is None
    s.mark_deleted(b, 6)
    assert s.by_path("/h/a", deleted=True)["id"] == b
    assert not s.revive(a) or s.by_path("/h/a")["id"] == a


def test_store_move_carries_what_is_inside():
    s = Store()
    d = s.add("folder", "", path="/h/Lease")
    f = s.add("file", "", path="/h/Lease/letter.odt", parent=d)
    s.add("file", "", path="/h/Lease2/other")
    s.move(d, "/h/Leases", None, None)
    assert s.get(f)["path"] == "/h/Leases/letter.odt"
    assert s.by_path("/h/Lease2/other") is not None   # a sibling with the same prefix is left alone
    assert s.search("Leases")[0]["id"] in (d, f)


def test_store_changes_fold_together():
    s = Store()
    f = s.add("file", "", path="/h/log.txt")
    s.event(100, "change", f, "you", via="foot")
    s.event(130, "change", f, "you", via="foot")
    s.event(500, "change", f, "you", via="foot")
    s.event(510, "change", f, "turn", actor_thing=9)
    evs = s.events(f)
    assert [(e["t"], e["n"]) for e in evs] == [(510, 1), (500, 1), (100, 2)]


def test_store_merge_things_moves_history():
    s = Store()
    placeholder = s.upsert_key("turn", "unit:bombadil-turn-1", "a turn now running")
    real = s.upsert_key("turn", "turn:4", "install the VPN")
    f = s.add("file", "", path="/h/x", made_by="turn", made_by_thing=placeholder)
    s.event(1, "create", f, "turn", placeholder)
    s.link(f, placeholder, "made_by", 1)
    s.merge_things(real, placeholder)
    assert s.get(placeholder) is None
    assert s.get(f)["made_by_thing"] == real
    assert s.links_from(f)[0]["dst"] == real
    assert s.events(f)[0]["actor_thing"] == real


def test_store_rolls_back_a_failed_transaction():
    s = Store()
    with pytest.raises(RuntimeError), s.tx():
        s.add("file", "", path="/h/a")
        raise RuntimeError
    assert s.by_path("/h/a") is None


def test_store_record_of_saves_folds_bursts_and_answers_for_a_time():
    s = Store()
    env = (b"/h/.env", None, 0)
    for t in (100, 130, 180):          # one burst: one row, stretched
        s.add_written([(t, *env)], now=200)
    s.add_written([(500, *env), (500, b"/h/new", b"/h/old", 1)], now=600)
    assert s.one("SELECT COUNT(*) AS n FROM written")["n"] == 3
    assert [r["path"] for r in s.written(150, 160)] == [b"/h/.env"]
    assert s.written(250, 400) == []   # nothing was saved then
    assert sorted((r["path"], r["old"], r["whole"]) for r in s.written(499, 501)) == [
        (b"/h/.env", None, 0), (b"/h/new", b"/h/old", 1)]


def test_store_record_of_saves_is_bounded_in_rows_and_age(monkeypatch):
    monkeypatch.setattr(storemod, "WRITTEN_KEEP", 100)
    s = Store()
    count = lambda: s.one("SELECT COUNT(*) AS n FROM written")["n"]
    assert s.add_written([(1000.0 + i, f"/h/{i}".encode(), None, 0) for i in range(100)], now=1100) == 0.0
    cut = max(s.add_written([(1100.0 + i, f"/h/{100 + i}".encode(), None, 0)], now=2000) for i in range(900))
    assert 100 <= count() <= 110
    assert cut >= 1880 and s.written(0, cut) == []          # the oldest went, and it says up to when
    assert s.written(1999, 1999)[0]["path"] == b"/h/999"    # the newest stayed
    s.add_written([(5_000_000.0, b"/h/late", None, 0)], now=5_000_000.0)
    assert count() == 1                                     # the rest were older than the record goes back


# -- rules --

@pytest.mark.parametrize("rel,kind,private", [
    ("notes.md", "thing", False),
    ("Projects/x/src/main.py", "thing", False),
    ("Projects/x/node_modules/a/index.js", "skip", False),
    ("Projects/x/target/debug/x", "skip", False),
    (".cache/thumbnails/a.png", "skip", False),
    (".config/chromium/Default/History", "skip", False),
    (".config/hypr/hyprland.lua", "thing", False),
    (".bashrc", "thing", False),
    (".ssh/id_ed25519", "thing", True),
    ("Documents/passwords.txt", "thing", True),
    ("Downloads/lease.pdf.crdownload", "skip", False),
    ("notes.md.swp", "skip", False),
    (".notes.md.swp", "skip", False),
    ("4913", "skip", False),
    ("Apps/passwords/data/vault.json", "rollup", True),
    ("Apps/passwords/main.qml", "thing", False),
    (".local/share/Trash/files/a", "trash", False),
    (".local/state/bombadil/brain.db", "skip", False),
])
def test_rules_classify(rel, kind, private):
    v = rules.classify(f"/home/u/{rel}", "/home/u")
    assert (v.kind, v.private) == (kind, private)


def test_rules_outside_home_and_etc():
    assert rules.classify("/usr/lib/libc.so", "/home/u").kind == "skip"
    assert rules.classify("/etc/resolv.conf", "/home/u").kind == "thing"
    assert rules.classify("/etc/ld.so.cache", "/home/u").kind == "skip"
    assert rules.classify("/etc/shadow", "/home/u").private


@pytest.mark.parametrize("rel,is_dir,area", [
    ("notes.md", False, ("home", "Home")),
    ("Lease", True, ("folder", "Lease")),
    ("Lease/letter.odt", False, ("folder", "Lease")),
    ("Documents/Taxes 2026/w2.pdf", False, ("folder", "Taxes 2026")),
    ("Documents/Taxes 2026", True, ("folder", "Taxes 2026")),
    ("Documents/cv.pdf", False, ("folder", "Documents")),
    ("Projects/bombadil/src/a.py", False, ("project", "bombadil")),
    ("Apps/passwords/main.qml", False, ("app", "passwords")),
])
def test_rules_areas(rel, is_dir, area):
    a = rules.area_of(f"/home/u/{rel}", "/home/u", is_dir)
    assert (a.kind, a.title) == area
    assert rules.area_of("/etc/hosts", "/home/u").kind == "system"


def test_gitignore_asks_git_in_one_batch(tmp_path):
    repo = tmp_path / "Projects" / "x"
    (repo / ".git").mkdir(parents=True)
    calls = []

    def run(cmd, input, **kw):
        calls.append((cmd, input))

        class R:
            returncode = 0
            stdout = "build/out.o\0"
        return R()
    g = rules.GitIgnore(runner=run)
    got = g.ignored([str(repo / "build/out.o"), str(repo / "src/a.c"), str(tmp_path / "loose.txt")], stop=str(tmp_path))
    assert got == {str(repo / "build/out.o")}
    assert len(calls) == 1 and calls[0][1] == "build/out.o\0src/a.c\0"
    g.ignored([str(repo / "build/out.o")], stop=str(tmp_path))
    assert len(calls) == 1   # remembered


# -- actors --

def test_actors_turn_session_app_you_system():
    assert actors.from_event({"cgroup": TURN_CG, "comm": "bash"}) == actors.Actor(
        "turn", "unit:bombadil-turn-99-3-1727429990", "bash")
    dev = "/user.slice/user-1000.slice/user@1000.service/bombadil.slice/bombadil-dev.slice/" \
          "bombadil-dev-bombadil.slice/bombadil-dev-bombadil-builder.scope"
    assert actors.from_event({"cgroup": dev, "comm": "node"}).key == "session:bombadil"
    esc = "/x/bombadil-dev.slice/bombadil-dev-my\\x2dapp.slice/s.scope"
    assert actors.from_event({"cgroup": esc}).key == "session:my-app"
    app = actors.from_event({"cgroup": YOU_CG, "chain": [[9, "python3", "python3 /usr/bin/bombadil-app run passwords"]]})
    assert app.key == "app:passwords"
    you = actors.from_event({"cgroup": YOU_CG, "uid": 1000, "comm": "nvim", "chain": FOOT})
    assert (you.kind, you.via, you.prog) == ("you", "foot", "nvim")
    assert actors.from_event({"cgroup": "/system.slice/x.service", "uid": 0, "comm": "pacman"}).kind == "system"
    assert actors.from_event({"op": "offline"}).kind == "unknown"


@pytest.mark.parametrize("chain", [
    [[9, "python3", "python3 -I /usr/bin/bombadil-home-files put 3 4"]],
    [[9, "sudo", "sudo -n bombadil-home-files put 3 4"], [8, "python3", "python3 -m bombadil.agentd"]],
])
def test_what_undo_puts_back_is_nobodys_save(chain):
    ran = actors.from_event({"cgroup": YOU_CG, "uid": 0, "comm": chain[0][1], "chain": chain})
    assert ran.kind == "system"
    # Looking at the helper's own file, or a helper of yours of that name without root, is still you.
    look = [[9, "vim", "sudo vim /usr/bin/bombadil-home-files"]]
    assert actors.from_event({"cgroup": YOU_CG, "uid": 0, "comm": "vim", "chain": look}).kind == "you"
    assert actors.from_event({"cgroup": YOU_CG, "uid": 1000, "comm": "python3", "chain": chain}).kind == "you"


def test_actors_session_names_come_from_the_registry(tmp_path):
    reg = tmp_path / "sessions.json"
    reg.write_text('[{"name": "builder", "unit": "bombadil-dev-bombadil-builder.scope"}]')
    cg = "/a/bombadil-dev.slice/bombadil-dev-bombadil.slice/bombadil-dev-bombadil-builder.scope"
    assert actors.from_event({"cgroup": cg}, actors.Sessions(reg)).key == "session:bombadil/builder"


# -- words --

def test_words_when_and_sentences():
    now = time.mktime((2026, 9, 27, 15, 0, 0, 0, 0, -1))   # a Sunday
    assert words.when(now - 3600, now) == "14:00"
    assert words.when(now - 86400, now) == "yesterday 15:00"
    assert words.when(now - 5 * 86400, now) == "Tue 15:00"
    assert words.when(now - 30 * 86400, now) == "28 Aug"
    turn = words.Who("turn", 41, "install the VPN")
    assert words.made_sentence(turn, now - 6 * 86400, now) == "Made by the machine in turn 41, “install the VPN”, on Monday."
    assert words.made_sentence(words.Who("you", via="foot"), now - 60, now) == "You made it in the terminal today at 14:59."
    assert words.who(words.Who("session", name="builder", project="Bombadil")) == "builder on Bombadil"
    assert words.quoted("x" * 100, 10) == "“xxxxxxxxx…”"


# -- ingest --

def test_ingest_a_turn_makes_a_file_and_its_number_arrives_later(brain):
    store, ing, home = brain
    t0 = 1000.0
    ing.apply([ev("create", f"{home}/setup-wg.sh", t0, TURN_CG, [[1, "bash", "bash -c x"]], gone=True),
               ev("write", f"{home}/setup-wg.sh", t0 + 1, TURN_CG, [[1, "bash", "bash -c x"]], gone=True)])
    f = store.by_path(f"{home}/setup-wg.sh")
    running = store.get(f["made_by_thing"])
    assert running["kind"] == "turn" and running["title"] == "a turn now running"
    ing.turn_row({"t": t0 + 9, "started": t0 - 1, "n": 41, "unit": "bombadil-turn-99-3-1727429990",
                  "prompt": "install the VPN", "files": {"wrote": [f"{home}/setup-wg.sh"], "read": []}}, 41)
    turn = store.by_key("turn:41")
    assert store.get(f["id"])["made_by_thing"] == turn["id"]
    assert turn["title"] == "install the VPN"
    assert store.turn_by_unit("bombadil-turn-99-3-1727429990")["n"] == 41
    # the turn's own record did not add a second change: the watcher already saw it
    assert [e["kind"] for e in store.events(f["id"])] == ["create"]   # the save that filled it folds in
    # a late event from the same scope lands on the numbered turn
    ing.apply([ev("write", f"{home}/setup-wg.sh", t0 + 120, TURN_CG, [])])
    assert store.events(f["id"])[0]["actor_thing"] == turn["id"]


def test_ingest_save_by_rename_keeps_the_thing(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/notes.md", 1, chain=FOOT), ev("write", f"{home}/notes.md", 2, chain=FOOT)])
    first = store.by_path(f"{home}/notes.md")["id"]
    # an editor writes .notes.md.tmp-ish name that is not a temp pattern, then renames it over
    ing.apply([ev("create", f"{home}/notes.md.new1", 100), ev("write", f"{home}/notes.md.new1", 101),
               ev("rename", f"{home}/notes.md", 102, old=f"{home}/notes.md.new1")])
    assert store.by_path(f"{home}/notes.md")["id"] == first
    assert store.by_path(f"{home}/notes.md.new1") is None
    assert store.by_path(f"{home}/notes.md.new1", deleted=True) is None   # scaffolding is purged


def test_ingest_vim_backup_rename_then_write_keeps_the_thing(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/a.txt", 1)])
    first = store.by_path(f"{home}/a.txt")["id"]
    ing.apply([ev("rename", f"{home}/a.txt~", 50, old=f"{home}/a.txt"),
               ev("create", f"{home}/a.txt", 50.1), ev("write", f"{home}/a.txt", 50.2),
               ev("delete", f"{home}/a.txt~", 50.3)])
    assert store.by_path(f"{home}/a.txt")["id"] == first


def test_ingest_move_rename_trash_and_delete(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/Lease", 1, dir=True), ev("create", f"{home}/Lease/letter.odt", 2)])
    letter = store.by_path(f"{home}/Lease/letter.odt")["id"]
    ing.apply([ev("rename", f"{home}/Documents/Lease", 100, old=f"{home}/Lease", dir=True)])
    moved = store.get(letter)
    assert moved["path"] == f"{home}/Documents/Lease/letter.odt"
    assert store.get(moved["area"])["title"] == "Lease"
    ing.apply([ev("rename", f"{home}/.local/share/Trash/files/letter.odt", 200, old=moved["path"])])
    assert store.get(letter)["deleted"] == 200
    assert store.events(letter)[0]["kind"] == "trash"


def test_ingest_a_download_comes_from_its_page(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/Downloads/lease.pdf.crdownload", 1, chain=CHROME),
               ev("rename", f"{home}/Downloads/lease.pdf", 2, chain=CHROME,
                  old=f"{home}/Downloads/lease.pdf.crdownload")])
    f = store.by_path(f"{home}/Downloads/lease.pdf")
    assert (f["made_by"], f["made_via"]) == ("you", "chromium")
    ing.visit("https://rent-portal.example/renewal#top", "Lease renewal 2026", 0.5)
    ing.download(f"{home}/Downloads/lease.pdf", "https://cdn.example/l.pdf", "https://rent-portal.example/renewal", 2.5)
    page = store.by_key("url:https://rent-portal.example/renewal")
    assert page["title"] == "Lease renewal 2026"
    assert store.links_from(f["id"], ("came_from",))[0]["dst"] == page["id"]
    assert store.get(page["area"])["title"] == "rent-portal.example"
    ing.download(f"{home}/Downloads/lease.pdf", "https://cdn.example/l.pdf", "https://rent-portal.example/renewal", 3)
    assert len([e for e in store.events(f["id"]) if e["kind"] == "download"]) == 1


def test_ingest_apps_data_counts_as_the_app(brain):
    store, ing, home = brain
    ing.apply([ev("write", f"{home}/Apps/passwords/data/vault.json", 5,
                  chain=[[9, "python3", "python3 bombadil-app run passwords"]])])
    app = store.by_key("app:passwords")
    assert app is not None and store.by_path(f"{home}/Apps/passwords/data/vault.json") is None
    assert store.events(app["id"])[0]["actor"] == "app"


def test_ingest_turn_rows_link_what_was_read(brain, tmp_path):
    store, ing, home = brain
    src = f"{home}/Downloads/lease.pdf"
    open(src, "w").close()
    ing.apply([ev("create", src, 1)])
    out = f"{home}/letter.odt"
    open(out, "w").close()
    ing.turn_row({"t": 20, "started": 10, "n": 57, "prompt": "draft a reply", "files": {"wrote": [out], "read": [src]}}, 57)
    letter = store.by_path(out)
    assert letter["made_by"] == "turn"
    assert store.links_from(letter["id"], ("came_from",))[0]["dst"] == store.by_path(src)["id"]


def test_ingest_packages_and_facts(brain):
    store, ing, home = brain
    turn = ing.turn(3, prompt="install ffmpeg", started=1, ended=9)
    ing.package("ffmpeg", "2:7.1-1", "install", 5, Who("turn", turn, "pacman"))
    pkg = store.by_key("package:ffmpeg")
    assert store.get(pkg["area"])["key"] == "system"
    assert store.links_from(pkg["id"], ("made_by",))[0]["dst"] == turn
    ing.package("ffmpeg", "2:7.1-1", "remove", 50, Who("system", None, "pacman"))
    assert store.by_key("package:ffmpeg")["deleted"] == 50
    ing.facts(["- Morgan likes dark themes", "# heading", "- uses zsh"], 10, Who("turn", turn), "memory.md")
    ing.facts(["- Morgan likes dark themes"], 20, Who("you"), "memory.md")
    live = store.q("SELECT title FROM things WHERE kind = 'fact' AND deleted IS NULL")
    assert [r["title"] for r in live] == ["Morgan likes dark themes"]


def test_ingest_found_reads_xattrs(brain, tmp_path):
    store, ing, home = brain
    p = f"{home}/made.sh"
    open(p, "w").close()
    try:
        os.setxattr(p, "user.bombadil.made_by", b"turn 41")
    except OSError:
        pytest.skip("no user xattrs here")
    tid = ing.found(p, os.stat(p), False)
    thing = store.get(tid)
    assert thing["made_by"] == "turn" and store.get(thing["made_by_thing"])["key"] == "turn:41"


def test_fingerprint_url():
    assert fingerprint_url("HTTPS://Example.org/a?b=1#frag") == "https://example.org/a?b=1"
    assert fingerprint_url("chrome://settings") is None
    assert fingerprint_url("not a url") is None


def test_a_name_that_is_not_utf8_is_left_out_and_the_batch_goes_on(brain):
    store, ing, home = brain
    bad = os.fsdecode(os.fsencode(home) + b"/caf\xe9.txt")   # surrogate-escaped, as os.listdir gives it
    assert rules.classify(bad, home) == rules.SKIP
    ing.apply([ev("create", bad, 1000.0), ev("create", f"{home}/good.txt", 1001.0)])
    assert store.by_path(f"{home}/good.txt") is not None


def test_dot_folders_that_are_not_things_are_not_made_for_what_is_inside(brain):
    store, ing, home = brain
    os.makedirs(f"{home}/.config/hypr")
    ing.apply([ev("create", f"{home}/.config/hypr/hyprland.lua", 1000.0)])
    assert store.by_path(f"{home}/.config/hypr/hyprland.lua") is not None
    assert store.by_path(f"{home}/.config/hypr") is not None
    assert store.by_path(f"{home}/.config") is None
    assert store.search("config") == [] or all(r["path"] != f"{home}/.config" for r in store.search("config"))


def test_folders_keep_their_inode_so_a_move_is_seen(brain):
    store, ing, home = brain
    os.makedirs(f"{home}/Lease")
    ino = os.stat(f"{home}/Lease").st_ino
    ing.apply([ev("create", f"{home}/Lease", 1000.0, dir=True, ino=ino)])
    assert store.by_path(f"{home}/Lease")["ino"] == ino
    folder = store.by_path(f"{home}/Lease")
    ing.found(f"{home}/Lease", os.stat(f"{home}/Lease"), True)
    assert store.get(folder["id"])["ino"] == ino


def test_a_turn_unit_named_with_scope_on_the_end_still_matches(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/x.sh", 1000.0, TURN_CG, [])])
    tid = ing.turn(7, unit="bombadil-turn-99-3-1727429990.scope", prompt="make x")
    assert store.get(store.by_path(f"{home}/x.sh")["made_by_thing"])["id"] == tid


# -- review: what the first pass got wrong --

def test_a_folder_move_leaves_a_sibling_that_differs_only_in_case_alone():
    # SQLite's LIKE ignores case, so moving Docs used to take docs/ with it (or crash on the unique path).
    s = Store()
    d = s.add("folder", "", path="/h/Docs")
    s.add("file", "", path="/h/Docs/a.txt", parent=d)
    d2 = s.add("folder", "", path="/h/docs")
    b = s.add("file", "", path="/h/docs/a.txt", parent=d2)
    s.move(d, "/h/Notes", None, None)
    assert s.get(b)["path"] == "/h/docs/a.txt"
    assert s.by_path("/h/Notes/a.txt") is not None
    assert s.mark_deleted(d2, 5) == [d2, b]
    assert s.by_path("/h/Notes/a.txt")["deleted"] is None


def test_a_folder_move_onto_stale_things_replaces_them_instead_of_failing():
    s = Store()
    d = s.add("folder", "", path="/h/A")
    moved = s.add("file", "", path="/h/A/x", parent=d)
    stale = s.add("file", "", path="/h/B/x")   # the brain missed that this one went
    s.move(d, "/h/B", None, None)
    assert s.by_path("/h/B/x")["id"] == moved
    assert s.get(stale)["deleted"] is not None


def test_a_renamed_project_takes_its_new_name():
    s = Store()
    p = s.add("project", "old", path="/h/Projects/old")
    s.move(p, "/h/Projects/new", None, None)
    assert s.get(p)["title"] == "new"
    assert [t["id"] for t in s.search("new")] == [p]


def test_search_survives_odd_input():
    s = Store()
    a = s.add("file", "", path="/h/lease-2026.pdf")
    b = s.add("file", "", path="/h/Ärger.txt")
    s.add("file", "", path="/h/50%_off.txt")
    assert s.search("abc\x00def") == []                          # a NUL used to raise
    assert s.search('"lease') == [] and s.search("a'b\"c") == [] and s.search("***") == []
    assert [t["id"] for t in s.search("pdf le")] == [a]          # a long word and a short one together
    assert [t["id"] for t in s.search("ärg")] == [b]             # not just ASCII
    assert [t["id"] for t in s.search("50%")] == [s.by_path("/h/50%_off.txt")["id"]]
    assert s.search("_") == []                                   # a wildcard is a letter here


def test_a_commit_that_fails_does_not_leave_the_store_stuck_in_a_transaction():
    s = Store()

    class Flaky:
        """The connection, but the first COMMIT fails (a full disk)."""
        def __init__(self, db):
            self.db, self.failed = db, False

        def execute(self, sql, *a):
            if sql == "COMMIT" and not self.failed:
                self.failed = True
                raise sqlite3.OperationalError("database or disk is full")
            return self.db.execute(sql, *a)

        def __getattr__(self, name):
            return getattr(self.db, name)
    s.db = Flaky(s.db)
    with pytest.raises(sqlite3.OperationalError), s.tx():
        s.add("file", "", path="/h/a")
    assert s.by_path("/h/a") is None
    s.add("file", "", path="/h/b")          # the next write works
    assert s.by_path("/h/b") is not None


def test_an_app_folder_made_again_brings_the_app_back(brain):
    store, ing, home = brain
    qml = f"{home}/Apps/notes/main.qml"
    ing.apply([ev("create", f"{home}/Apps/notes", 1, dir=True), ev("create", qml, 2)])
    app = store.by_key("app:notes")["id"]
    ing.apply([ev("delete", qml, 100), ev("delete", f"{home}/Apps/notes", 100.1, dir=True)])
    assert store.get(app)["deleted"] is not None
    ing.apply([ev("create", f"{home}/Apps/notes", 200, dir=True), ev("create", qml, 201)])
    assert store.get(app)["deleted"] is None
    assert store.by_path(f"{home}/Apps/notes")["id"] == app


def test_a_file_restored_from_the_trash_is_the_same_thing(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/a.txt", 1)])
    a = store.by_path(f"{home}/a.txt")["id"]
    ing.apply([ev("rename", f"{home}/.local/share/Trash/files/a.txt", 100, old=f"{home}/a.txt")])
    ing.apply([ev("rename", f"{home}/a.txt", 400, old=f"{home}/.local/share/Trash/files/a.txt")])
    assert store.by_path(f"{home}/a.txt")["id"] == a and store.get(a)["deleted"] is None
    # restored somewhere else it is still that file
    ing.apply([ev("rename", f"{home}/.local/share/Trash/files/a.txt", 500, old=f"{home}/a.txt")])
    ing.apply([ev("rename", f"{home}/Downloads/b.txt", 600, old=f"{home}/.local/share/Trash/files/a.txt")])
    assert store.by_path(f"{home}/Downloads/b.txt")["id"] == a
    assert store.get(a)["title"] == "b.txt"


def test_a_folder_restored_from_the_trash_brings_what_was_inside(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/Lease", 1, dir=True), ev("create", f"{home}/Lease/letter.odt", 2)])
    folder = store.by_path(f"{home}/Lease")["id"]
    letter = store.by_path(f"{home}/Lease/letter.odt")["id"]
    ing.apply([ev("rename", f"{home}/.local/share/Trash/files/Lease", 100, old=f"{home}/Lease", dir=True)])
    assert store.get(letter)["deleted"] == 100
    trashed = f"{home}/.local/share/Trash/files/Lease"
    ing.apply([ev("rename", f"{home}/Documents/Lease", 200, old=trashed, dir=True)])
    assert store.by_path(f"{home}/Documents/Lease")["id"] == folder
    assert store.by_path(f"{home}/Documents/Lease/letter.odt")["id"] == letter
    assert store.get(letter)["deleted"] is None


def test_a_file_that_is_not_the_trash_restore_is_still_new(brain):
    store, ing, home = brain
    ing.apply([ev("rename", f"{home}/x.txt", 5, old=f"{home}/.local/share/Trash/files/x.txt")])
    assert store.by_path(f"{home}/x.txt") is not None   # somebody else's trash: it appears


def test_an_editor_delete_and_write_is_a_save_not_a_deletion(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/b.txt", 1)])
    b = store.by_path(f"{home}/b.txt")["id"]
    ing.apply([ev("delete", f"{home}/b.txt", 500), ev("create", f"{home}/b.txt", 501),
               ev("write", f"{home}/b.txt", 501.5)])
    assert [e["kind"] for e in store.events(b)] == ["change", "create"]
    # and the backup-and-rename dance leaves no "moved to a.txt~" behind either
    ing.apply([ev("create", f"{home}/a.txt", 10)])
    a = store.by_path(f"{home}/a.txt")["id"]
    ing.apply([ev("rename", f"{home}/a.txt~", 600, old=f"{home}/a.txt"), ev("create", f"{home}/a.txt", 600.1),
               ev("write", f"{home}/a.txt", 600.2), ev("delete", f"{home}/a.txt~", 600.3)])
    assert [e["kind"] for e in store.events(a)] == ["change", "create"]
    # a real delete, later, still is one
    ing.apply([ev("delete", f"{home}/a.txt", 900)])
    assert store.events(a)[0]["kind"] == "delete"


def test_a_session_is_found_again_after_the_brain_starts_over(brain):
    store, ing, home = brain
    sess = actors.Actor("session", "session:bombadil/builder", "node")
    ing.who(sess)
    with store.tx():
        for table in ("things", "events", "links", "turns", "descriptions", "search"):
            store.x(f"DELETE FROM {table}")
    other = store.add("file", "", path=f"{home}/x")   # takes the id the session had
    w = ing.who(sess)
    assert w.thing != other and store.get(w.thing)["key"] == "session:bombadil/builder"


def test_a_page_key_never_carries_a_password():
    assert fingerprint_url("https://me:hunter2@Example.org:8443/a?b=1") == "https://example.org:8443/a?b=1"
    assert fingerprint_url("https://user@example.org/") == "https://example.org/"


def test_a_folder_moved_in_from_out_of_sight_is_known_with_what_is_inside(brain):
    store, ing, home = brain
    os.makedirs(f"{home}/Projects/x/src")
    for name in ("Projects/x/src/main.py", "Projects/x/README.md", "Projects/x/notes.txt.swp"):
        open(f"{home}/{name}", "w").close()
    ing.apply([ev("rename", f"{home}/Projects/x", 100, old=f"{home}/.cache/x", dir=True)])
    assert store.by_path(f"{home}/Projects/x/src/main.py") is not None
    assert store.by_path(f"{home}/Projects/x/README.md") is not None
    assert store.by_path(f"{home}/Projects/x/notes.txt.swp") is None
    assert store.by_path(f"{home}/Projects/x")["kind"] == "project"


def test_a_file_renamed_to_a_private_name_stays_private_and_so_do_folders_moved_into_ssh(brain):
    store, ing, home = brain
    ing.apply([ev("create", f"{home}/notes.txt", 1), ev("create", f"{home}/keys", 2, dir=True),
               ev("create", f"{home}/keys/a", 3)])
    ing.apply([ev("rename", f"{home}/secret-notes.txt", 10, old=f"{home}/notes.txt")])
    assert store.by_path(f"{home}/secret-notes.txt")["private"] == 1
    ing.apply([ev("rename", f"{home}/.ssh/keys", 20, old=f"{home}/keys", dir=True)])
    assert store.by_path(f"{home}/.ssh/keys/a")["private"] == 1
    ing.apply([ev("rename", f"{home}/plain.txt", 30, old=f"{home}/secret-notes.txt")])
    assert store.by_path(f"{home}/plain.txt")["private"] == 1   # once private, always


def test_rules_browser_profile_and_network_secrets():
    home = "/home/u"
    for rel in (".config/bombadil/chromium/Default/Login Data", ".config/bombadil/chromium/Default/Cache/1"):
        assert rules.classify(f"{home}/{rel}", home).kind == "skip"
    assert rules.classify(f"{home}/.config/bombadil/config.toml", home).kind == "thing"
    for path in ("/etc/wireguard/wg0.conf", "/etc/NetworkManager/system-connections/home.nmconnection",
                 "/etc/ssl/private/site.pem", "/etc/openvpn/client.conf", "/etc/iwd/Home.psk",
                 "/etc/wpa_supplicant/wpa_supplicant.conf", "/etc/ppp/chap-secrets",
                 "/etc/cryptsetup-keys.d/root.key"):
        assert rules.classify(path, home) == rules.Verdict("thing", private=True), path
    assert not rules.classify("/etc/hosts", home).private
    assert not rules.classify("/etc/wireguard-tools.conf", home).private   # the folder, not a name like it


def test_actors_sudo_in_your_terminal_is_you_and_root_services_are_the_system():
    vim = [[9, "vim", "vim /etc/hosts"], [8, "sudo", "sudo vim /etc/hosts"], *FOOT[1:]]
    you = actors.from_event({"cgroup": YOU_CG, "uid": 0, "comm": "vim", "chain": vim})
    assert (you.kind, you.via) == ("you", "foot")
    service = {"cgroup": "/system.slice/pacman-x.service", "uid": 0, "comm": "pacman"}
    assert actors.from_event(service).kind == "system"
    assert actors.from_event({"cgroup": "/init.scope", "uid": 0, "comm": "systemd", "gone": True,
                              "chain": [[1, "systemd", "systemd"]]}).kind == "system"


def test_actors_a_writer_that_left_is_not_named_after_the_compositor():
    gone = actors.from_event({"cgroup": YOU_CG, "uid": 1000, "comm": "Hyprland", "gone": True,
                              "chain": [[2, "Hyprland", "Hyprland"]]})
    assert (gone.kind, gone.via) == ("you", "")


def test_actors_escaped_names_are_utf8_and_app_names_are_plain():
    cg = "/x/bombadil-dev.slice/bombadil-dev-caf\\xc3\\xa9.slice/s.scope"
    assert actors.from_event({"cgroup": cg}).key == "session:café"
    chain = [[9, "python3", "python3 /usr/bin/bombadil-app run ../../etc"]]
    assert actors.from_event({"cgroup": YOU_CG, "uid": 1000, "chain": chain}).kind == "you"


def test_words_a_time_that_makes_no_sense_reads_as_nothing_not_a_crash():
    for t in (1e30, -1e30, float("inf")):
        assert words.when(t, 1e9) == "" and words.on_day(t, 1e9) == ""


def test_a_label_on_a_file_that_makes_no_sense_is_not_believed(brain):
    store, ing, home = brain
    for label in (b"turn 99999999999999", b"turn 0", b"app ../../etc", b"session"):
        p = f"{home}/x-{abs(hash(label))}.txt"
        open(p, "w").close()
        try:
            os.setxattr(p, "user.bombadil.made_by", label)
        except OSError:
            pytest.skip("no user xattrs here")
        tid = ing.found(p, os.stat(p), False)
        assert store.get(tid)["made_by"] == "before", label
    assert store.last_turn() == 0


def test_what_is_inside_a_moved_folder_moves_to_its_area(brain):
    store, ing, home = brain
    os.makedirs(f"{home}/Lease")
    ing.apply([ev("create", f"{home}/Downloads/stuff", 1, dir=True),
               ev("create", f"{home}/Downloads/stuff/a.pdf", 2), ev("create", f"{home}/Lease", 3, dir=True)])
    a = store.by_path(f"{home}/Downloads/stuff/a.pdf")
    assert store.get(a["area"])["title"] == "Downloads"
    ing.apply([ev("rename", f"{home}/Lease/stuff", 100, old=f"{home}/Downloads/stuff", dir=True)])
    assert store.get(store.get(a["id"])["area"])["title"] == "Lease"
    # a folder that holds areas (Projects) gives each child its own
    ing.apply([ev("create", f"{home}/Old/x", 200, dir=True), ev("create", f"{home}/Old/x/m.py", 201)])
    ing.apply([ev("rename", f"{home}/Projects", 300, old=f"{home}/Old", dir=True)])
    m = store.by_path(f"{home}/Projects/x/m.py")
    assert m is not None and store.get(m["area"])["title"] == "x"


def test_a_turn_with_no_prompt_gets_the_title_turn_n(brain):
    store, ing, _home = brain
    tid = ing.turn_thing_for_unit("bombadil-turn-99-3-1727429990")
    assert store.get(tid)["title"] == "a turn now running"
    assert ing.turn(5, unit="bombadil-turn-99-3-1727429990.scope") == tid
    assert store.get(tid)["title"] == "turn 5"
    assert [t["id"] for t in store.search("turn 5")] == [tid]
    assert store.search("running") == []
    other = store.upsert_key("turn", "turn:6", "turn")   # a bare "turn" is no title either
    assert ing.turn(6) == other
    assert store.get(other)["title"] == "turn 6"


def test_upsert_key_sets_a_title_only_when_it_changed_and_search_follows():
    s = Store()
    a = s.upsert_key("page", "url:https://x.org/", "Lease renewal", url="https://x.org/")
    before = s.q("SELECT rowid, title FROM search")
    assert s.upsert_key("page", "url:https://x.org/", "Lease renewal") == a
    assert s.q("SELECT rowid, title FROM search") == before
    assert s.upsert_key("page", "url:https://x.org/", "Rent increase") == a
    assert s.get(a)["title"] == "Rent increase"
    assert [t["id"] for t in s.search("increase")] == [a]
    assert s.search("renewal") == []
    assert s.upsert_key("page", "url:https://x.org/") == a   # no title given: the title stays
    assert s.get(a)["title"] == "Rent increase"


# -- a shell turn's writer can be gone before the watcher reads it --

UNIT = "bombadil-turn-99-9-1727429990"
AGENTD = [[3, "python3", "/usr/bin/python3 /usr/bin/agentd"], [2, "systemd", "systemd --user"]]


def gone(op, path, t, chain=AGENTD, **extra):
    """A save whose writer had exited: the watcher names its nearest live ancestor, outside the scope."""
    return ev(op, path, t, YOU_CG, chain, gone=True, **extra)


def test_a_save_by_a_writer_that_left_is_the_running_turns_when_the_ancestor_is_agentd(brain):
    store, ing, home = brain
    tid = ing.turn_started(9, UNIT + ".scope", "!echo hi > x.txt", 1000.0)
    ing.apply([gone("create", f"{home}/x.txt", 1003.0, chain=AGENTD, comm="python3")])
    f = store.by_path(f"{home}/x.txt")
    assert (f["made_by"], f["made_by_thing"], f["made_via"]) == ("turn", tid, "")
    assert store.get(tid)["key"] == "turn:9"


def test_a_late_save_counts_for_the_turn_for_ten_seconds_after_it_ended(brain):
    store, ing, home = brain
    ing.turn_started(9, UNIT, "!make", 1000.0)
    ing.turn_ended(1010.0, n=9)
    ing.apply([gone("create", f"{home}/late.txt", 1015.0), gone("create", f"{home}/later.txt", 1021.0),
               gone("create", f"{home}/early.txt", 999.0)])
    assert store.by_path(f"{home}/late.txt")["made_by"] == "turn"
    assert store.by_path(f"{home}/later.txt")["made_by"] != "turn"
    assert store.by_path(f"{home}/early.txt")["made_by"] != "turn"


def test_a_write_from_your_terminal_stays_yours_while_a_turn_runs(brain):
    store, ing, home = brain
    ing.turn_started(9, UNIT, "!sleep 30", 1000.0)
    ing.apply([gone("create", f"{home}/a.txt", 1003.0, chain=FOOT),                       # via foot and bash
               ev("create", f"{home}/b.txt", 1004.0),                                # a live writer, no gone
               gone("create", f"{home}/c.txt", 1005.0,
                    chain=[[5, "nvim", "nvim agentd.py"], [4, "bash", "bash"], [2, "Hyprland", "Hyprland"]])])
    for name in ("a", "b", "c"):
        f = store.by_path(f"{home}/{name}.txt")
        assert (f["made_by"], f["made_by_thing"]) == ("you", None), name


def test_a_late_save_is_not_a_turns_when_none_ran_or_agentd_says_it_ended(brain):
    store, ing, home = brain
    ing.apply([gone("create", f"{home}/none.txt", 1003.0)])
    assert store.by_path(f"{home}/none.txt")["made_by"] != "turn"
    ing.turn_started(9, UNIT, "!x", 1000.0)
    ing.turn_ended(1005.0, n=8)   # another turn's end changes nothing
    assert ing.running["end"] is None
    ing.turn_started(10, UNIT + "-2", "!y", 1100.0)
    assert ing.running["n"] == 10 and ing.running["unit"] == UNIT + "-2"
