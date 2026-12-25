"""What the probes must not say, and when they must not speak.

A coding session's project, an app's name and an app's own error stay out of evidence and report; a path goes
whole however its name is spelled; and a sleep, a second screen, a card they raised or an app they closed is
not a finding.
"""

import json
import time
from dataclasses import replace

import pytest

from bombadil.loop import findings, probes, report, runner
from bombadil.loop.findings import FindingsStore
from bombadil.loop.probes import Observation, run_probe

T0 = 1_790_680_000.0
UP = {"connected": True, "ponged": True, "latency": 0.01}


@pytest.fixture(autouse=True)
def their_machine(home, monkeypatch):
    monkeypatch.setenv("HOME", "/home/alex")
    monkeypatch.setenv("USER", "alex")
    monkeypatch.setenv("LOGNAME", "alex")
    monkeypatch.setenv("BOMBADIL_STATE", str(home / "state"))
    monkeypatch.delenv("BOMBADIL_LOOP", raising=False)


@pytest.fixture
def store(home):
    s = FindingsStore()
    yield s
    s.close()


def one(probe_id, obs):
    results = run_probe(probe_id, obs)
    assert len(results) == 1, results
    return results[0]


def kept(store, result, obs) -> str:
    """Everything a finding leaves behind: its row, the evidence on disk, and the report."""
    found = store.record(replace(result, retry_after=None), T0, obs=obs)
    assert found is not None
    evidence = findings.Path(found.evidence, "evidence.json").read_text()
    rep = report.build(found)
    return "\n".join([json.dumps(found.to_dict()), evidence, rep.render(), report.issue_url(rep, copy=None).url])


# -- whose window it is --

def window(klass, workspace, at=(0, 0), size=(3000, 800)):
    return {"class": klass, "at": list(at), "size": list(size), "workspace": workspace, "floating": True,
            "mapped": True, "hidden": False, "monitor": 0, "title": "Okafor"}


def monitor(special="", **kw):
    return {"id": 0, "name": "DP-1", "width": 1920, "height": 1080, "x": 0, "y": 0, "scale": 1.0, "transform": 0,
            "activeWorkspace": {"id": 1, "name": "1"}, "specialWorkspace": {"id": 0, "name": special}, **kw}


def test_a_sessions_project_and_an_apps_name_are_in_neither_the_evidence_nor_the_report(store):
    clients = [window("bombadil-session-acme-claude", {"id": 1, "name": "1"}),
               window("bombadil-app-mums-pills", {"id": -90, "name": "special:app-mums-pills"}),
               window("foot", {"id": -91, "name": "special:tax-papers"}),
               window("bombadil-something-of-acme", {"id": 1, "name": "1"})]
    obs = Observation(clients=clients, monitors=[monitor("special:app-mums-pills")], now=T0)
    bad = one("window-oversize", obs)
    assert bad.ok is False
    said = kept(store, bad, obs)
    for word in ("acme", "mums", "pills", "tax", "Okafor"):
        assert word not in said, word
    assert "bombadil-session" in said and "special:app" in said


@pytest.mark.parametrize("klass, kind", [
    ("bombadil-details", "bombadil-details"), ("bombadil-browser", "bombadil-browser"),
    ("bombadil-terminal", "bombadil-terminal"), ("bombadil-bar", "bombadil-bar"),
    ("bombadil-app-notes", "bombadil-app"), ("bombadil-session-acme-codex-2", "bombadil-session"),
    ("bombadil-new-thing", "bombadil"), ("foot", "other"),
])
def test_only_a_known_class_is_written_down(klass, kind):
    assert probes.window_kind({"class": klass, "workspace": {"id": 1, "name": "1"}}) == kind


def test_only_a_known_special_workspace_is_named():
    assert probes.special_kind({"id": -98, "name": "special:details"}) == "special:details"
    assert probes.special_kind({"id": -90, "name": "special:app-diary"}) == "special:app -90"
    assert probes.special_kind({"name": "special:app-diary"}) == "special:app"
    assert probes.special_kind({"id": -91, "name": "special:divorce"}) == "special:other -91"
    assert probes.special_kind({"id": 3, "name": "divorce"}) == probes.special_kind(None) == ""


def test_the_picture_draws_the_app_that_shows_and_not_the_ones_put_away(store):
    """Three apps, each on its own special workspace, whose names are not written down: only one is on the screen."""
    clients = [window("bombadil-app-" + name, {"id": n, "name": "special:app-" + name}, at=(100 * -n - 8900, 100), size=size)
               for name, n, size in (("diary", -90, (3000, 800)), ("pills", -91, (500, 500)), ("debts", -92, (700, 300)))]
    screen = monitor()
    screen["specialWorkspace"] = {"id": -90, "name": "special:app-diary"}
    obs = Observation(clients=clients, monitors=[screen], now=T0)
    drawn = report._picture({"windows": [findings._window(c) for c in clients], "monitors": [findings._monitor(screen)]})
    assert drawn.count("app") == 1, drawn
    said = kept(store, one("window-oversize", obs), obs)
    assert not any(word in said for word in ("diary", "pills", "debts"))


# -- a path, however its name is spelled --

PATHS = [
    ("ENOENT: no such file or directory, open '/home/alex/Documents/Mum's will/draft 2.odt'", ["Mum", "will", "draft"]),
    ("[Errno 13] Permission denied: \"/home/alex/Documents/Mum's will/draft 2.odt\"", ["Mum", "will", "draft"]),
    ("cannot read '/home/alex/Documents/Biopsy results (Okafor)/scan.pdf'", ["Biopsy", "Okafor", "scan"]),
    ("cannot read /home/alex/Documents/Biopsy results (Okafor)/scan.pdf: denied", ["Biopsy", "Okafor", "scan"]),
    ("cannot read (/mnt/usb/Biopsy [Okafor] (copy)/scan 1.pdf)", ["Biopsy", "Okafor", "copy", "scan"]),
    ("saved '/home/alex/R&D/acme bid.txt'", ["R&D", "acme", "bid"]),
    ("saved /mnt/usb/R&D/acme bid.txt", ["R&D", "acme", "bid"]),
    ("saved '/mnt/usb/the boys' school/fees 2.ods' again", ["boys", "school", "fees"]),
    ("saved '/mnt/usb/plan: the 'big' move/a.txt'", ["plan", "big", "move"]),
    ("failed:/mnt/usb/Tax #1/a.txt", ["usb", "Tax", "a.txt"]),
    ("open '/home/alex/Mum's file that was cut off he", ["Mum", "file", "cut"]),
    ("open /run/media/alex/Tax Papers/2025.pdf", ["alex", "Tax", "Papers", "2025"]),
    ("cannot open file:///mnt/usb/a b/c's.txt", ["usb", "b/", "c's"]),
    ("open 'file:///home/alex/a: b/c's.txt'", ["b/", "c's"]),
    (r"cat: '/home/alex/Mum'\''s will.odt': No such file or directory", ["Mum", "will"]),       # as a shell quotes it
    ("near '/home/alex/Mum''s will.odt'", ["Mum", "will"]),                                       # as SQL does
    ("cannot read (/home/alex/Documents/1) Divorce plan.odt)", ["Divorce", "plan"]),
    ("cannot read [/mnt/usb/b] Okafor/[1] scan.pdf]", ["usb", "Okafor", "scan"]),
    ("cannot read (/mnt/usb/Tax papers", ["usb", "Tax", "papers"]),
    ("\x1b[31m/mnt/usb/Tax papers/a.txt\x1b[0m", ["usb", "Tax", "a.txt"]),
    ("ld: cannot find -lx in -L/mnt/usb/Tax papers", ["usb", "Tax", "papers"]),
    (r"Traceback\n/mnt/usb/Tax papers", ["usb", "Tax", "papers"]),
    ("open //mnt/usb/Tax papers", ["usb", "Tax", "papers"]),
    ("open ~okafor/Tax papers", ["okafor", "Tax", "papers"]),
    ("open /home/alex-okafor/Tax papers", ["okafor", "Tax", "papers"]),
    ("open /run/user/1000/gvfs/smb-share:server=acme/a.txt", ["acme", "a.txt"]),
    ("open /run/user/1000/doc/1f/Tax.pdf", ["Tax"]),
]


@pytest.mark.parametrize("line, gone", PATHS)
def test_a_path_goes_whole_however_its_name_is_spelled(line, gone):
    for scrubbed in (report._line(line), probes.scrub_text(line), findings._redact(line, []), probes.strip_line(line)):
        for word in gone:
            assert word.lower() not in scrubbed.lower(), (scrubbed, word)


def test_what_stands_after_a_quoted_or_bracketed_path_stays():
    line = "rename '/home/alex/Mum's a.txt' -> '/mnt/b c.txt' failed: can't write 'x'"
    assert probes.scrub_text(line) == "rename '<path>' -> '<path>' failed: can't write 'x'"
    assert report._line(line) == "rename '~' -> '<path>' failed: can't write 'x'"
    assert probes.scrub_text("0.3.1 (/home/alex/bin/qs) runs") == "0.3.1 (<path>) runs"
    assert report._line("loaded /usr/lib/qt6/x.so (Qt 6) from '/etc/xdg/a.conf'") == \
        "loaded /usr/lib/qt6/x.so (Qt 6) from '/etc/xdg/a.conf'"
    assert probes.scrub_text("see qrc:/qt/qml/Bombadil/Card.qml or https://example.com/a/b") == \
        "see qrc:/qt/qml/Bombadil/Card.qml or https://example.com/a/b"
    assert probes.scrub_text("(see (/mnt/a/b) for details)") == "(see (<path>) for details)"
    assert probes.scrub_text("(/mnt/a/x) and (/mnt/b/y) ok") == "(<path>) and (<path>) ok"


def test_what_only_looks_like_a_path_or_a_home_stays():
    for line in ("took ~5 seconds", "1/2 or and/or", "a - b/c -d", "/run/user/1000/bus is there"):
        assert report._line(line) == line
    assert report._line("open /home/alex") == "open ~"


def test_a_very_long_line_costs_no_time():
    began = time.monotonic()
    for piece in ("'/a/b' ", "'/a/b c d ' ", "(/a/b) ", "' x", "/a/b: ", "~/a (b", "\"/home/alex/x\", ", "[/a/b: ",
                  "(/a/b ", "/a/b) ", "//", "~"):
        line = piece * (30_000 // len(piece))
        for scrub in (probes.scrub_text, probes.strip_line, report._line):
            assert "home" not in scrub(line)
    assert time.monotonic() - began < 5          # it took 3 s a line when every path read the rest of it


# -- an app's own error --

def day_after_day(store, error):
    """The same failure on three days: a friction counts when it comes back."""
    found = None
    for t in (T0 - 2 * 86400, T0 - 86400, T0):
        obs = Observation(tool_results=[failed_check(error, t - 60), failed_check(error, t - 30)], now=t)
        found = store.record(one("app-check", obs), t, obs=obs) or found
    assert found is not None
    return found


def failed_check(error, t=T0, turn="a-1"):
    text = "create_app: check FAILED. The files are written.\n" + json.dumps({"ok": False, "errors": [error]})
    return {"turn": turn, "tool": "mcp__bombadil-os__create_app", "ok": True, "t": t, "text": text}


@pytest.mark.parametrize("error, word", [
    ("app.py:12: ValueError: no balance for Okafor in Barclays", "Okafor"),
    ("main.qml:9: TypeError: Cannot read property 'okafor' of undefined", "okafor"),
    ("main.qml:3:1: OkaforCard is not a type", "Okafor"),
    ("main.qml:3:1: Type OkaforCard unavailable", "Okafor"),
    ('main.qml:1:1: module "okafor.ledger" is not installed', "okafor"),
])
def test_an_apps_own_error_stays_on_this_machine(store, error, word):
    obs = Observation(tool_results=[failed_check(error, T0 - 60), failed_check(error, T0 - 30)], now=T0)
    bad = one("app-check", obs)
    assert bad.observed == "create_app failed its check again for the same piece"
    found = day_after_day(store, error)
    rep = report.build(found)
    for text in (found.observed, found.fp, rep.render(), report.issue_url(rep, copy=None).url):
        assert word.lower() not in text.lower()


@pytest.mark.parametrize("error, said", [
    ("main.qml:14:9: Type Panel unavailable", "Type Panel unavailable"),
    ("main.qml:14:9: Store is not a type", "Store is not a type"),
    ('main.qml:1:1: module "QtQuick.Charts" is not installed', 'module "QtQuick.Charts" is not installed'),
])
def test_a_piece_of_the_kits_or_of_qts_is_named_in_the_report(store, error, said):
    obs = Observation(tool_results=[failed_check(error, T0 - 60), failed_check(error, T0 - 30)], now=T0)
    bad = one("app-check", obs)
    assert bad.observed == f"create_app failed its check again for the same piece: {said}"
    assert said in report.build(day_after_day(store, error)).render()


def test_two_apps_own_errors_are_two_findings(store):
    first = day_after_day(store, "main.qml:9: OkaforCard is not a type")
    assert first.fp != day_after_day(store, "main.qml:9: TallyRow is not a type").fp


# -- when there is nothing wrong --

def test_a_sleep_does_not_make_the_bar_look_dead():
    clock, slept = [T0], [0.0]
    looks = {"bar": lambda: {"alive_at": T0 - 5}, "agentd": lambda: UP, "agentd_started": lambda: T0 - 9000}
    r = runner.Runner(looks, None, {}, clock=lambda: clock[0], sleep=lambda s: None, offset=lambda: 50.0 + slept[0])

    def alive():
        return [x.ok for x in run_probe("bar-alive", r.observe(["bar", "agentd"]))]
    assert alive() == [True]
    clock[0] += 3600
    slept[0] += 3590                 # the lid was closed for most of it
    assert r.woke_at is None and alive() == [None]
    clock[0] += 70
    assert alive() == [None]         # the bar gets as long as it always has to say it is there
    clock[0] += 10
    assert alive() == [False]        # and then it is gone after all


def test_a_bar_that_answered_since_the_sleep_is_judged_as_ever():
    def alive(age, woke):
        return one("bar-alive", Observation(bar={"alive_at": T0 - age}, now=T0, agentd=UP, woke_at=woke)).ok
    assert alive(3600, T0 - 20) is None
    assert alive(3600, None) is False
    assert alive(80, T0 - 100) is False
    assert alive(10, T0 - 20) is True


def test_a_clock_that_only_drifts_is_no_sleep():
    drift = [0.0]
    r = runner.Runner({}, None, {}, clock=lambda: T0, sleep=lambda s: None, offset=lambda: drift[0])
    for _ in range(20):
        drift[0] += 1.0
        r.observe([])
    assert r.woke_at is None


def test_a_drawer_on_the_other_screen_is_not_a_drawer_without_a_keyboard():
    drawer = window("bombadil-details", {"id": -97, "name": "special:details"}, size=(1000, 700))
    left = monitor("special:details", focused=False)
    right = monitor(id=1, name="HDMI-A-1", x=1920, focused=True)

    def focus(*monitors):
        return one("drawer-focus", Observation(clients=[drawer], monitors=list(monitors), now=T0,
                                               activewindow={"class": "firefox"})).ok
    assert focus(left, right) is None
    assert focus({**left, "focused": True}, {**right, "focused": False}) is False
    assert focus({**left, "focused": None}, {**right, "focused": None}) is False    # no telling: as ever


def test_the_noticed_card_over_an_app_is_not_the_line_over_an_app():
    app = {**window("bombadil-app-notes", {"id": 1, "name": "1"}, (690, 210), (540, 660))}
    rect = {"x": 510, "y": 500, "w": 900, "h": 300}

    def under(name):
        bar = {"alive_at": T0 - 2, "screens": {"DP-1": {"w": 1920, "h": 1080, "rects": [{"name": name, **rect}]}}}
        return one("window-under-bar", Observation(clients=[app], monitors=[monitor()], bar=bar, now=T0)).ok
    assert under("statusLine") is False
    assert under("noticedCard") is not False
