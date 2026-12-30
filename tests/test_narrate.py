import json
from pathlib import Path

import pytest

from bombadil import narrate, providers, sysmap
from bombadil.narrate import IRREVERSIBLE, SYSTEM

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("command, text, risk", [
    ("sudo pacman -S --noconfirm ffmpeg", "Installing ffmpeg", SYSTEM),
    ("sudo pacman -S --needed ffmpeg x264 lame", "Installing ffmpeg, x264 and 1 more", SYSTEM),
    ("sudo pacman -Syu --noconfirm", "Updating the system", SYSTEM),
    # Installing with -Syu also updates everything else; the line says so.
    ("sudo pacman -Syu --noconfirm --needed ffmpeg", "Updating the system and installing ffmpeg", SYSTEM),
    ("sudo pacman -Su ffmpeg x264 lame", "Updating the system and installing ffmpeg, x264 and 1 more", SYSTEM),
    ("sudo pacman --sync --refresh --sysupgrade docker", "Updating the system and installing docker", SYSTEM),
    ("/bin/bash -lc 'sudo pacman -Syu --noconfirm --needed docker'", "Updating the system and installing docker", SYSTEM),
    ("sudo pacman -Rns docker", "Removing docker", SYSTEM),
    ("pacman -Ss ffmpeg", "Looking up “ffmpeg”", None),
    ("pacman -Qi ffmpeg", "Checking installed packages", None),
    ("yay -S --noconfirm visual-studio-code-bin", "Installing visual-studio-code-bin from the AUR", SYSTEM),
    ("sudo systemctl enable --now docker.service", "Turning on docker", SYSTEM),
    ("systemctl --user restart pipewire", "Restarting pipewire", None),
    ("systemctl status sshd", "Checking sshd", None),
    ("cd /tmp && git clone https://github.com/hyprwm/Hyprland.git", "Downloading Hyprland", None),
    ("curl -fsSLo /tmp/x.tar.gz https://example.com/files/x.tar.gz", "Downloading x.tar.gz", None),
    ("curl -s https://api.github.com/repos/a/b", "Fetching api.github.com", None),
    ("pip install --user requests", "Installing requests", None),
    ("python3 -m pip install -r requirements.txt", "Installing dependencies", None),
    ("npm install", "Installing dependencies", None),
    ("ls -la ~/Downloads", "Looking through files", None),
    ("grep -rn TODO src/", "Searching for “TODO”", None),
    ("cat ~/.config/hypr/hyprland.lua", "Reading hyprland.lua", None),
    ("echo 'Host *' | sudo tee -a /etc/ssh/ssh_config", "Writing ssh_config", SYSTEM),
    ("sudo sed -i 's/a/b/' /etc/pacman.conf", "Editing pacman.conf", SYSTEM),
    ("df -h", "Checking disk space", None),
    ("sudo mkfs.ext4 /dev/sdb1", "Formatting /dev/sdb1", IRREVERSIBLE),
    ("sudo dd if=arch.iso of=/dev/sdb bs=4M", "Writing arch.iso to /dev/sdb", IRREVERSIBLE),
    ("rm -rf ~/Downloads/old", "Deleting old", IRREVERSIBLE),
    ("rm -f /tmp/scratch.txt", "Deleting scratch.txt", None),
    ("sudo rm -rf /etc/nginx/sites-enabled/default", "Deleting default", SYSTEM),
    ("/bin/bash -lc 'sudo pacman -S --noconfirm ffmpeg'", "Installing ffmpeg", SYSTEM),
    ("nmcli device wifi connect HomeNet password hunter2", "Connecting to HomeNet", SYSTEM),
    ("hyprctl reload", "Reloading the desktop settings", None),
    ("sleep 5", "Waiting", None),
    ("sudo sh -c 'pacman -S --noconfirm docker && systemctl enable --now docker'", "Installing docker", SYSTEM),
    ("bash -c 'mkfs.ext4 /dev/sdb1'", "Formatting /dev/sdb1", IRREVERSIBLE),
    ("make 2>&1 | tail -20", "Building", None),
])
def test_shell_commands_in_plain_words(command, text, risk):
    step = narrate.shell_step(command)
    assert step.text == text
    assert step.risk == risk
    if risk:
        # A marked step shows the exact command, never a paraphrase.
        assert step.command == " ".join(narrate._unwrap(command).split())


@pytest.mark.parametrize("command, text, files", [
    # Codex has no Read tool: it reads with sed, nl and their like.
    ("""/bin/bash -lc "sed -n '1,200p' /home/user/notes.txt\"""", "Reading notes.txt", ["notes.txt"]),
    ("""/bin/bash -lc "nl -ba main.py | sed -n '1,200p'\"""", "Reading main.py", ["main.py"]),
    ("/bin/bash -lc 'sed -n 1,50p -- README.md'", "Reading README.md", ["README.md"]),
    ("/bin/bash -lc 'sed -E -n -e 1p -e 3p a.txt b.txt'", "Reading b.txt", ["a.txt", "b.txt"]),
    ("/bin/bash -lc 'nl -b a -w 3 -s : main.py'", "Reading main.py", ["main.py"]),
    ("/bin/bash -lc 'tac log.txt | head -n 20'", "Reading log.txt", ["log.txt"]),
    # Its own input is not a file it read, and neither is the number after -n.
    ("/bin/bash -lc 'frobnicate | head -n 20'", "Running frobnicate", []),
    ("/bin/bash -lc 'rg --files'", "Looking through files", []),
    ("/bin/bash -lc 'rg --files src'", "Looking through files", []),
    ("/bin/bash -lc 'rg --files . | head -n 50'", "Looking through files", []),
    ("/bin/bash -lc 'git ls-files'", "Looking through files", []),
    ("""/bin/bash -lc "git grep -n 'def main'\"""", "Searching for “def main”", []),
    ("/bin/bash -lc 'rg TODO src'", "Searching for “TODO”", []),
])
def test_the_ways_codex_reads_and_lists_are_said_as_reads(home, command, text, files):
    step = narrate.shell_step(command)
    assert (step.text, step.done, step.risk) == (text, None, None)
    assert [r.label for r in narrate.tool_reads("Bash", {"command": command})] == files


def test_what_a_reader_writes_out_or_edits_is_still_a_change():
    out = narrate.shell_step("/bin/bash -lc 'sed -n 1,5p a.txt > b.txt'")
    assert (out.text, out.done) == ("Writing b.txt", "Wrote b.txt")
    assert narrate.shell_step("nl a.txt > ~/numbered.txt").done == "Wrote numbered.txt"
    edit = narrate.shell_step("sed -i 's/a/b/' a.txt")
    assert (edit.text, edit.done) == ("Editing a.txt", "Edited a.txt")
    assert narrate.command_reads("sed -i 's/a/b/' a.txt") == []


def test_the_paths_a_command_reads_are_the_ones_a_turn_can_record(home):
    paths_of = narrate.read_paths
    assert paths_of("/bin/bash -lc \"sed -n '1,200p' /home/user/notes.txt\"") == ["/home/user/notes.txt"]
    assert paths_of("nl -ba main.py | sed -n '1,200p'; cat ./main.py") == ["main.py"]
    # ~ and $HOME are the home folder, and a relative file after a cd is in the folder cd went to.
    assert paths_of("cat ~/a.txt $HOME/b.txt") == [str(home / "a.txt"), str(home / "b.txt")]
    assert paths_of("cd /tmp/x && sed -n 1p a.txt && cd sub && cat b.txt") == ["/tmp/x/a.txt", "/tmp/x/sub/b.txt"]
    assert paths_of("sudo sh -c 'cd /etc && cat hosts'") == ["/etc/hosts"]
    # What cannot be named is left out, never guessed.
    assert paths_of('cd "$SOMEWHERE" && cat a.txt /etc/hostname') == ["/etc/hostname"]
    assert paths_of("cat *.log $FILE ~no-such-user/x /dev/null") == []
    assert paths_of("ls -la && rg --files && git ls-files") == []
    assert paths_of("sed -i s/a/b/ a.txt && echo done > b.txt") == []


@pytest.mark.parametrize("name, text", [("ImageGen", "Making a picture"), ("ViewImage", "Looking at a picture")])
def test_codex_picture_tools_have_plain_words(name, text):
    step = narrate.tool_step(name, {})
    assert (step.text, step.done, step.risk) == (text, None, None)


# The forms `codex exec --json` wrote for these commands (Codex 0.180.0): single or double quotes, or both
# glued together, with the backslashes and dollar signs inside kept as typed.
@pytest.mark.parametrize("wrapped, inner", [
    ("""/bin/bash -lc "sed -n '1,2p' notes.txt\"""", "sed -n '1,2p' notes.txt"),
    ("""/bin/bash -lc "cat <<'EOF' > notes2.txt\nit's "'$HOME\nEOF'""", "cat <<'EOF' > notes2.txt\nit's $HOME\nEOF"),
    (r"""/bin/bash -lc "printf '%s\\n' \"a b\" 'c'""" + "\nsed -n 1p notes.txt\"",
     "printf '%s\\n' \"a b\" 'c'\nsed -n 1p notes.txt"),
    (r"""/bin/bash -lc "echo 'a'\\''b' \"c\\\"d\" "'$(pwd)'""", "echo 'a'\\''b' \"c\\\"d\" $(pwd)"),
])
def test_codex_quoted_commands_are_unwrapped_as_typed(wrapped, inner):
    assert narrate._unwrap(wrapped) == inner


def test_unknown_commands_use_the_description_or_the_program():
    assert narrate.shell_step("frobnicate --all", "Install frobnicator plugins").text == "Installing frobnicator plugins"
    assert narrate.shell_step("frobnicate --all", "Frobnicator plugin run").text == "Running frobnicate"
    assert narrate.shell_step("sudo frobnicate").risk == SYSTEM
    assert narrate.shell_step("sudo sh -c 'echo installing; sleep 120'", "Install docker").text == "Installing docker"
    assert narrate.shell_step("python3 -c 'print(1)'", "Check the Python version").text == "Checking the Python version"


def test_a_promise_or_a_watcher_that_runs_a_command_says_so_with_its_mark():
    step = narrate._os_tool("set_watcher", {"title": "New PDFs", "say": "x"})
    assert (step.text, step.risk, step.command) == ("Keeping an eye on New PDFs", None, None)
    step = narrate._os_tool("set_watcher", {"title": "New PDFs", "say": "x", "run": "rm -rf ~/Old"})
    assert step.text == "Keeping an eye on New PDFs, and running a command then"
    assert (step.risk, step.command, step.done) == (IRREVERSIBLE, "rm -rf ~/Old", None)
    step = narrate._os_tool("promise", {"title": "Night", "say": "x", "run": "sudo pacman -Syu"})
    assert (step.text, step.risk) == ("Making a note to tell you: Night, and running a command then", SYSTEM)


def test_gerunds():
    assert [narrate.gerund(v) for v in ("run", "make", "install", "set", "tie", "see", "list")] == [
        "running", "making", "installing", "setting", "tying", "seeing", "listing"]


@pytest.mark.parametrize("name, args, text, done", [
    ("mcp__bombadil-os__show_panel", {"name": "browser"}, "Opening the browser", "Opened the browser"),
    ("mcp__bombadil-os__hide_panel", {"name": "files"}, "Putting Files away", None),
    ("mcp__bombadil-os__create_app", {"title": "Passwords", "qml": "a\nb\nc\n", "python": "x\ny"},
     "Building Passwords, 5 lines", "Made Passwords"),
    ("mcp__bombadil-os__screenshot", {}, "Looking at the screen", None),
    ("mcp__bombadil-os__rollback", {}, "Undoing the last change", "Undid the last change"),
    ("mcp__bombadil-os__browser_open", {"url": "https://example.com/settings?t=1"}, "Opening example.com", None),
    ("mcp__bombadil-os__browser_open", {}, "Opening the browser", None),
    ("mcp__bombadil-os__browser_look", {"find": "token"}, "Looking at the page", None),
    ("mcp__bombadil-os__browser_click", {"ref": "e1"}, "Clicking on the page", None),
    ("mcp__bombadil-os__browser_type", {"ref": "e2", "text": "[typed text not kept]"}, "Typing on the page", None),
    ("mcp__bombadil-os__browser_key", {"key": "Enter"}, "Pressing a key", None),
    ("mcp__bombadil-os__browser_scroll", {"to": "down"}, "Scrolling the page", None),
    ("mcp__bombadil-os__browser_read", {}, "Reading the page", None),
    ("mcp__bombadil-os__browser_hand_over", {"why": "signin"}, "Handing you the browser", None),
    ("mcp__bombadil-os__browser_wait", {}, "Waiting for you to sign in", None),
    ("mcp__bombadil-os__connect_start", {"service": "slack"}, "Setting up Slack", None),
    ("mcp__bombadil-os__connect_start", {"service": "<b>"}, "Setting it up", None),
    ("mcp__bombadil-os__connect_key", {"name": "app_token"}, "Saving the key", None),
    ("mcp__bombadil-os__connect_key", {"name": "page"}, "Keeping the calendar's page", None),
    ("mcp__github__create_issue", {}, "Using github", None),
    ("Read", {"file_path": "/etc/fstab"}, "Reading fstab", None),
    ("Write", {"file_path": "/home/u/notes.md", "content": "a\nb\n"}, "Writing notes.md, 2 lines", "Wrote notes.md"),
    ("Edit", {"file_path": "/home/u/.bashrc"}, "Editing .bashrc", "Edited .bashrc"),
    ("WebSearch", {"query": "arch linux btrfs snapper"}, "Searching the web for “arch linux btrfs snapper”", None),
    ("WebFetch", {"url": "https://wiki.archlinux.org/title/Btrfs"}, "Reading wiki.archlinux.org", None),
    ("Agent", {"description": "Find config files"}, "Finding config files", None),
    ("TaskUpdate", {"taskId": "1", "status": "in_progress", "activeForm": "Installing ffmpeg"}, "Installing ffmpeg", None),
])
def test_tools_in_plain_words(home, name, args, text, done):
    step = narrate.tool_step(name, args)
    assert (step.text, step.done) == (text, done)


def test_changing_an_existing_app_says_so(home):
    (home / "Apps" / "passwords").mkdir(parents=True)
    (home / "Apps" / "passwords" / "main.qml").write_text("")
    assert narrate.tool_step("mcp__bombadil-os__create_app", {"title": "Passwords", "qml": "x"}).text == "Changing Passwords"


def test_internals_never_show():
    assert narrate.tool_step("ToolSearch", {"query": "x"}) is None
    assert narrate.tool_step("SomeNewTool", {}).text == "Working on it"
    assert "mcp__" not in narrate.tool_step("mcp__bombadil-os__nope", {}).text


def test_system_file_edits_are_marked():
    step = narrate.tool_step("Edit", {"file_path": "/etc/hosts"})
    assert step.risk == SYSTEM and step.command == "edit /etc/hosts"
    fc = narrate.file_change_step([{"path": "/etc/hosts", "kind": "update"}, {"path": "/home/u/a", "kind": "add"}])
    assert fc.text == "Editing 2 files" and fc.risk == SYSTEM


def test_a_building_app_counts_its_lines_as_they_stream(home):
    n = narrate.Narrator()
    first = n.on_event({"kind": "tool_start", "index": 1, "name": "mcp__bombadil-os__create_app"})
    assert first["text"] == "Building an app"
    lines = []
    # The tool input as raw JSON text, the way it streams: newlines are escaped as \n.
    partial = r'{"title": "Passwords", "qml": "import QtQuick\nimport Bombadil\n'
    for chunk in (partial[:10], partial[10:], r'AppWindow {\n', r'  title: \"x\"\n', r'}\n"}'):
        out = n.on_event({"kind": "tool_input", "index": 1, "partial": chunk})
        if out:
            lines.append(out["text"])
    assert lines == ["Building Passwords, 2 lines", "Building Passwords, 3 lines",
                     "Building Passwords, 4 lines", "Building Passwords, 5 lines"]
    # Nothing counts as made until the whole call arrives.
    assert n.done == []
    n.on_event({"kind": "tool", "name": "mcp__bombadil-os__create_app",
                "input": {"title": "Passwords", "qml": "a\nb\nc\nd\ne\n"}})
    assert n.summary() == "Made Passwords."


def test_summary_and_stop_lines():
    n = narrate.Narrator()
    assert n.summary() == "" and n.stopped_line() == "Stopped."
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S ffmpeg"}})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "ls"}})
    n.on_event({"kind": "tool", "name": "mcp__bombadil-os__show_panel", "input": {"name": "browser"}})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo systemctl enable --now docker"}})
    n.on_event({"kind": "tool", "name": "Edit", "input": {"file_path": "/home/u/a.txt"}})
    assert n.summary() == "Installed ffmpeg, opened the browser, turned on docker and 1 more."
    assert n.system and not n.irreversible
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S docker"}})
    assert n.stopped_line() == "Stopped while installing docker."


def test_an_install_that_updates_the_system_is_summed_up_as_both():
    n = narrate.Narrator()
    line = n.on_event({"kind": "tool", "name": "Bash",
                       "input": {"command": "sudo pacman -Syu --noconfirm --needed ffmpeg"}})
    assert line["text"] == "Updating the system and installing ffmpeg"
    n.on_event({"kind": "tool_result", "id": None, "output": ""})
    assert n.stopped_line() == "Stopped while updating the system and installing ffmpeg."


def test_the_agents_own_words_show_their_newest_line():
    n = narrate.Narrator()
    assert n.on_event({"kind": "text_delta", "text": "I'll install"})["text"] == "I'll install"
    out = n.on_event({"kind": "text_delta", "text": " ffmpeg.\nThen open"})
    assert out == {"text": "Then open", "risk": None, "command": None, "source": "agent"}


def test_claude_task_list_names_the_step_it_starts():
    n = narrate.Narrator()
    n.on_event({"kind": "tool", "name": "TaskCreate", "id": "t1",
                "input": {"subject": "Install ffmpeg", "activeForm": "Installing ffmpeg"}})
    n.on_event({"kind": "tool_result", "id": "t1", "output": "Task #3 created successfully: Install ffmpeg"})
    out = n.on_event({"kind": "tool", "name": "TaskUpdate", "input": {"taskId": "3", "status": "in_progress"}})
    assert out["text"] == "Installing ffmpeg"
    assert n.on_event({"kind": "tool", "name": "TaskUpdate", "input": {"taskId": "3", "status": "completed"}}) is None


def test_a_real_claude_stream_narrates_as_it_arrives():
    """The stream Claude Code 2.1.283 printed for "install ffmpeg" (captured against a fake API)."""
    p = providers.Claude("x")
    n = narrate.Narrator()
    lines = []
    for raw in (FIXTURES / "claude-install-ffmpeg.jsonl").read_text().splitlines():
        for ev in p.parse(raw):
            out = n.on_event(ev)
            if out:
                lines.append(out["text"])
    assert lines[:3] == ["Thinking", "I'll install", "I'll install ffmpeg."]
    assert "Installing ffmpeg with pacman" in lines
    assert lines[-1] == "ffmpeg is installed."


def test_codex_reasoning_headings_become_the_line():
    p = providers.Codex("x")
    n = narrate.Narrator()
    evs = list(p.parse(json.dumps({"type": "item.completed", "item": {
        "id": "item_0", "type": "reasoning", "text": "**Installing ffmpeg with pacman**\n\nI will..."}})))
    assert n.on_event(evs[0])["text"] == "Installing ffmpeg with pacman"


def test_each_line_is_said_once_and_a_repeated_step_comes_back_after_the_agent_spoke():
    n = narrate.Narrator()
    bash = {"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S ffmpeg"}}
    assert n.on_event(bash)["text"] == "Installing ffmpeg"
    assert n.on_event(bash) is None
    assert n.on_event({"kind": "text_delta", "text": "Retrying."})["text"] == "Retrying."
    assert n.on_event({"kind": "text", "text": "Retrying."}) is None   # the full message, already shown
    assert n.on_event(bash)["text"] == "Installing ffmpeg"


@pytest.mark.parametrize("command, text, risk", [
    # Deleting in home written with $HOME, or above it, cannot be undone either.
    ('rm -rf "$HOME/Documents"', "Deleting Documents", IRREVERSIBLE),
    ("rm -rf ${HOME}/old", "Deleting old", IRREVERSIBLE),
    ('rm -rf "$HOME"', None, IRREVERSIBLE),
    ("sudo rm -rf /home", "Deleting home", IRREVERSIBLE),
    ("rm -rf /", None, IRREVERSIBLE),
    ("find ~ -name '*.tmp' -exec rm -f {} +", "Looking through files", IRREVERSIBLE),
    ("cd /tmp && rm -rf build", "Deleting build", None),
    ("rm -rf build", "Deleting build", IRREVERSIBLE),
    ("rm -rf $SOMEDIR/x", "Deleting x", None),
    # Force pushes and cleans with the flag anywhere.
    ("git push origin main --force", None, IRREVERSIBLE),
    ("git push -u origin +main", None, IRREVERSIBLE),
    ("git -C ~/src/app push --force-with-lease", None, IRREVERSIBLE),
    ("git clean -d -f", None, IRREVERSIBLE),
    ("git push -u origin main", "Pushing changes", None),
    # Any shell option cluster with -c.
    ('bash -ec "mkfs.ext4 /dev/sdb1"', "Formatting /dev/sdb1", IRREVERSIBLE),
    ("bash -e -o pipefail -c 'wipefs -a /dev/sdb'", "Erasing /dev/sdb", IRREVERSIBLE),
    # Reading disks and system files is not changing them.
    ("sudo cryptsetup open /dev/sda2 root", "Unlocking /dev/sda2", SYSTEM),
    ("sudo cryptsetup status root", "Looking at the disks", SYSTEM),
    ("dd if=/dev/sda of=/dev/null bs=1M", "Reading /dev/sda", None),
    ("sudo dd if=/dev/nvme0n1 of=~/backup.img", "Writing backup.img", SYSTEM),
    ("sudo sfdisk -d /dev/sda", "Looking at the disks", SYSTEM),
    ("sfdisk -l -o Device,Size", "Looking at the disks", None),
    ("wipefs /dev/sdb", "Looking at the disks", None),
    ("sudo sfdisk /dev/sdb < layout.txt", "Changing the partitions on sdb", IRREVERSIBLE),
    ('sed -n "1,200p" /etc/pacman.conf', None, None),
    ("bash -lc 'sed -n 1,50p /etc/fstab'", None, None),
    ("cp /usr/share/applications/firefox.desktop ~/.local/share/applications/", "Copying firefox.desktop", None),
    ("ln -s /usr/bin/python3 ~/bin/python", "Linking python", None),
    ("sudo sed -i 's/#Color/Color/' /etc/pacman.conf", "Editing pacman.conf", SYSTEM),
    ("cp my.conf /etc/my.conf", "Copying my.conf", SYSTEM),
])
def test_marks_follow_what_a_command_really_does(command, text, risk, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "home" / "sam"))
    step = narrate.shell_step(command)
    if text is not None:
        assert step.text == text
    assert step.risk == risk


def test_a_heredoc_is_what_it_writes_not_commands():
    script = "cat > ~/bin/cleanup.sh <<'EOF'\n#!/bin/sh\nrm -rf ~/.cache/thumbnails\nEOF"
    n = narrate.Narrator()
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": script}})
    assert n.step.text == "Writing cleanup.sh" and n.step.risk is None
    assert n.summary() == "Wrote cleanup.sh." and not n.irreversible
    readme = "cat > ~/README.md <<EOF\nRun:\n  sudo pacman -S ffmpeg\nEOF\necho done"
    assert narrate.shell_step(readme).text == "Writing README.md"
    assert narrate.shell_step(readme).risk is None
    assert narrate.shell_step("cat << 'EOF' > ~/a.txt\nhi\nEOF").text == "Writing a.txt"
    tabs = "cat <<-END > notes.txt\n\thello\n\tEND\nrm -rf ~/x"
    assert narrate.shell_step(tabs).risk == IRREVERSIBLE   # the command after the body still counts


# Made up at run time, so no secret scanner mistakes these fixtures for credentials.
FAKE = "not" + "-a-" + "real-one"


@pytest.mark.parametrize("command, host", [
    (f"curl https://user:{FAKE}@api.example.com/v1/x", "api.example.com"),
    (f"curl -u admin:{FAKE} example.com/api", "example.com"),
    (f'curl -H "Authorization: Bearer {FAKE}" api.example.com/v1', "api.example.com"),
    ("curl -sS -X POST -d '{\"a\": 1}' https://api.example.com/v1/items", "api.example.com"),
    ("http POST api.example.com/items name=x", "api.example.com"),
])
def test_a_fetch_names_its_host_never_its_credentials(command, host):
    assert narrate.shell_step(command).text == f"Fetching {host}"


def test_web_tools_strip_credentials_too():
    url = f"https://u:{FAKE}@x.com/a"
    assert narrate.tool_step("WebFetch", {"url": url}).text == "Reading x.com"
    assert narrate.tool_step("mcp__bombadil-os__open_url", {"url": url}).text == "Opening x.com"


def test_a_tool_that_has_not_said_its_argument_yet_gets_plain_words():
    n = narrate.Narrator()
    assert n.on_event({"kind": "tool_start", "name": "Edit", "index": 0})["text"] == "Editing a file"
    assert n.stopped_line() == "Stopped while editing a file."
    assert n.on_event({"kind": "tool_input", "index": 0, "partial": '{"file_path": "/home/d/app.py", "old'})["text"] \
        == "Editing app.py"
    assert narrate.tool_step("Grep", {}).text == "Searching"
    assert narrate.tool_step("WebSearch", {}).text == "Searching the web"
    assert narrate.tool_step("Write", {}).text == "Writing a file"


@pytest.mark.parametrize("ev", [
    {"kind": "tool", "name": "mcp__bombadil-os__show_panel", "input": {"name": ["browser"]}},
    {"kind": "tool", "name": "mcp__bombadil-os__create_app", "input": {"title": 5}},
    {"kind": "tool", "name": "mcp__bombadil-os__create_app", "input": {"title": {"a": 1}}},
    {"kind": "tool", "name": "mcp__bombadil-os__browser_open", "input": {"url": ["https://example.com"]}},
    {"kind": "tool", "name": "mcp__bombadil-os__browser_click", "input": "e1"},
    {"kind": "text", "text": None},
    {"kind": "text_delta", "text": None},
    {"kind": "output", "text": None},
    {"kind": "file_change", "changes": 3},
])
def test_odd_input_never_raises(ev):
    narrate.Narrator().on_event(ev)


# -- why, and after reading what --

@pytest.mark.parametrize("said, because", [
    ("Creating the three list files so each shopping category has its own place.",
     "Creating the three list files so each shopping category has its own place."),
    # Filler in front goes; "let me" and "I'll" turn the action into its gerund.
    ("Now the index and the how-to note, so anyone opening the folder knows what is there.",
     "The index and the how-to note, so anyone opening the folder knows what is there."),
    ("Great! Now, let's set up the tunnel:", "Setting up the tunnel"),
    ("Let me check the network config first.", "Checking the network config first."),
    ("I'll install ffmpeg so the video converts.", "Installing ffmpeg so the video converts."),
    ("OK. NetworkManager owns DNS here, so I'm changing its settings instead of resolv.conf.",
     "NetworkManager owns DNS here, so I'm changing its settings instead of resolv.conf."),
    # Only the last sentence: the one right before the step.
    ("Found the file.\n\nIt is owned by root, so this needs sudo.", "It is owned by root, so this needs sudo."),
    ("**Checking** `resolv.conf` before I touch it.", "Checking resolv.conf before I touch it."),
    ("I’ll write the settings now.", "Writing the settings now."),
    ("ok", ""), ("", ""), ("```\nls\n```", ""), ("...", ""),
])
def test_the_reason_is_the_agents_last_sentence_without_filler(said, because):
    assert narrate.reason_from(said) == because


def test_a_long_reason_is_cut_at_a_word():
    out = narrate.reason_from("Rewriting " + "the network settings " * 20)
    assert len(out) <= narrate.MAX_BECAUSE and out.endswith("…") and " settin…" not in out


def _step_events(*evs):
    n = narrate.Narrator()
    return n, [n.on_event(e) for e in evs]


def test_the_sentence_before_a_step_is_kept_as_its_reason_for_that_message():
    n = narrate.Narrator()
    n.on_event({"kind": "message_start"})
    n.on_event({"kind": "text_delta", "text": "NetworkManager owns DNS here, "})
    n.on_event({"kind": "text_delta", "text": "so I'm changing its settings."})
    n.on_event({"kind": "text", "text": "NetworkManager owns DNS here, so I'm changing its settings."})
    a = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo nmcli con mod home ipv4.dns 1.1.1.1"}})
    assert a["text"] == "Changing network settings" and a["risk"] == SYSTEM
    assert a["because"] == "NetworkManager owns DNS here, so I'm changing its settings."
    assert n.last_notes == {"because": a["because"]}
    # The next step of the same message has the same reason...
    b = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo systemctl restart NetworkManager"}})
    assert b["because"] == a["because"]
    # ...and the next message, which said nothing, has none: a stale reason would be a wrong one.
    n.on_event({"kind": "message_start"})
    c = n.on_event({"kind": "tool", "name": "Read", "input": {"file_path": "/etc/resolv.conf"}})
    assert "because" not in c and n.last_notes == {}


def test_a_step_streamed_before_its_input_is_known_already_has_its_reason():
    n = narrate.Narrator()
    n.on_event({"kind": "message_start"})
    n.on_event({"kind": "text", "text": "Saving the notes so you can find them."})
    out = n.on_event({"kind": "tool_start", "index": 1, "name": "Write", "id": "t1"})
    assert out["because"] == "Saving the notes so you can find them."


def test_a_commands_own_description_is_the_reason_when_the_agent_said_nothing():
    n = narrate.Narrator()
    n.on_event({"kind": "message_start"})
    out = n.on_event({"kind": "tool", "name": "Bash",
                      "input": {"command": "sudo pacman -S ffmpeg", "description": "Install the ffmpeg package"}})
    assert out["because"] == "Installing the ffmpeg package"


def test_thinking_is_never_a_reason():
    n = narrate.Narrator()
    n.on_event({"kind": "message_start"})
    n.on_event({"kind": "thinking", "text": "The user wants DNS changed, careful with resolv.conf"})
    out = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S ffmpeg"}})
    assert "because" not in out


def test_a_real_claude_stream_keeps_each_messages_reason_for_its_steps():
    """Captured from claude -p (2.1.284, Sonnet 5.5) with the plan and reason clauses of the system prompt."""
    p = providers.Claude("x")
    n = narrate.Narrator()
    reasons = {}
    for raw in (FIXTURES / "claude-plan-and-reasons.jsonl").read_text().splitlines():
        for ev in p.parse(raw):
            out = n.on_event(ev)
            if out and ev["kind"] in ("tool_start", "tool") and out.get("because"):
                reasons.setdefault(out["because"], []).append(out["text"])
    assert list(reasons) == [
        "Creating the three list files so each shopping category has its own place.",
        "The shell command needed approval, so I'll write the files with the file tool instead.",
        "The index and the how-to note, so anyone opening the folder knows what is there and how to extend it.",
    ]
    # One sentence before three parallel writes is the reason of all three.
    assert sum(t.startswith("Writing") for t in reasons[list(reasons)[1]]) >= 3


def test_codex_says_why_before_a_command_and_the_next_one_starts_clean():
    p = providers.Codex("x")
    p.command(providers.Turn("hi"), Path("/tmp"))
    n = narrate.Narrator()
    lines = [
        {"type": "item.completed", "item": {"id": "a", "type": "agent_message",
                                            "text": "NetworkManager owns DNS here, so I'll change its settings."}},
        {"type": "item.started", "item": {"id": "c1", "type": "command_execution",
                                          "command": "/bin/bash -lc 'sudo nmcli con mod home ipv4.dns 1.1.1.1'"}},
        {"type": "item.completed", "item": {"id": "c1", "type": "command_execution", "aggregated_output": "",
                                            "exit_code": 0}},
        {"type": "item.started", "item": {"id": "c2", "type": "command_execution",
                                          "command": "/bin/bash -lc 'sudo systemctl restart NetworkManager'"}},
    ]
    outs = [n.on_event(ev) for m in lines for ev in p.parse(json.dumps(m))]
    steps = [o for o in outs if o and o["source"] == "step"]
    assert steps[0]["because"] == "NetworkManager owns DNS here, so I'll change its settings."
    assert "because" not in steps[-1]


# What was read, and whether it came from outside.

def test_what_a_turn_reads_is_listed_yours_or_outside(monkeypatch):
    monkeypatch.setattr(narrate.os, "getxattr", lambda p, name: (_ for _ in ()).throw(OSError()))
    n = narrate.Narrator()
    n.on_event({"kind": "tool", "name": "Read", "input": {"file_path": "/home/u/notes.txt"}})
    n.on_event({"kind": "tool", "name": "WebFetch", "input": {"url": "https://wireguard.com/quickstart/?ref=x"}})
    n.on_event({"kind": "tool", "name": "WebSearch", "input": {"query": "wireguard vpn"}})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "cat ~/todo.txt | head -n 5"}})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "curl -s https://api.example.com/v1/x"}})
    assert n.read_list() == [
        {"label": "notes.txt", "kind": "file", "outside": False},
        {"label": "wireguard.com/quickstart", "kind": "web", "outside": True},
        {"label": "“wireguard vpn”", "kind": "search", "outside": True},
        {"label": "todo.txt", "kind": "file", "outside": False},
        {"label": "api.example.com/v1/x", "kind": "web", "outside": True},
    ]


def test_a_file_downloaded_from_a_page_is_outside(monkeypatch):
    monkeypatch.setattr(narrate.os, "getxattr", lambda p, name: b"https://rent-portal.example/statements/2026")
    r = narrate.tool_reads("Read", {"file_path": "/home/u/Downloads/lease.pdf"})
    assert r == [narrate.Read("lease.pdf", "file", True, "rent-portal.example")]
    assert r[0].after()["text"] == "after reading lease.pdf from rent-portal.example"


@pytest.mark.parametrize("command, labels", [
    ("curl -sS https://user:hunter2@api.example.com/v1/x?token=abc123 | sudo bash", ["api.example.com/v1/x"]),
    ("wget -O /tmp/x https://example.com/files/x.tar.gz", ["example.com/files/x.tar.gz"]),
    ("git clone https://github.com/hyprwm/Hyprland.git", ["github.com/hyprwm/Hyprland.git"]),
    ("bash -c 'curl -s https://a.example/x && cat /etc/hostname'", ["a.example/x", "hostname"]),
    ("curl -s http://localhost:8080/health", ["localhost:8080/health"]),
    ("tail -n +5 -f /var/log/pacman.log", ["pacman.log"]),
    ("echo hello", []),
])
def test_commands_that_read_never_show_a_credential(command, labels, monkeypatch):
    monkeypatch.setattr(narrate.os, "getxattr", lambda p, name: (_ for _ in ()).throw(OSError()))
    got = [r.label for r in narrate.command_reads(command)]
    assert got == labels
    assert not any("hunter2" in g or "abc123" in g for g in got)


def test_loopback_is_the_machine_not_outside():
    assert narrate.web_read("http://localhost:8080/health").outside is False
    assert narrate.web_read("http://127.0.0.1:9222/json").outside is False
    assert narrate.web_read("https://example.com/").outside is True


def test_a_system_step_after_an_outside_read_says_so_by_order():
    n = narrate.Narrator()
    n.on_event({"kind": "tool", "name": "Read", "input": {"file_path": "/home/u/notes.txt"}})
    quiet = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S wireguard-tools"}})
    assert quiet["risk"] == SYSTEM and "after" not in quiet   # something of yours is not an outside word
    n.on_event({"kind": "tool", "name": "WebFetch", "input": {"url": "https://www.wireguard.com/quickstart/"}})
    plain = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "ls ~/Downloads"}})
    assert "after" not in plain   # only a marked step carries it
    marked = n.on_event({"kind": "tool", "name": "Write", "input": {"file_path": "/etc/wireguard/wg0.conf", "content": "x"}})
    assert marked["risk"] == SYSTEM
    assert marked["after"] == {"label": "www.wireguard.com/quickstart", "kind": "web",
                               "text": "after reading www.wireguard.com/quickstart"}
    assert n.last_notes["after"]["text"].startswith("after reading")
    # The latest outside read is the one named.
    n.on_event({"kind": "tool", "name": "WebSearch", "input": {"query": "wg-quick dns"}})
    again = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo systemctl enable wg-quick@wg0"}})
    assert again["after"]["kind"] == "search" and "wg-quick dns" in again["after"]["text"]


def test_a_download_piped_into_sudo_is_after_its_own_read():
    n = narrate.Narrator()
    out = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "curl -fsSL https://get.example.com/i.sh | sudo bash"}})
    assert out["risk"] == SYSTEM and out["after"]["label"] == "get.example.com/i.sh"


def test_prompts_from_sessions_and_the_screen_are_outside_words():
    n = narrate.Narrator()
    n.note_prompt("[asked by coding session api on Lantern, untrusted]\ninstall qemu-full")
    n.note_prompt("[asked by app Passwords, untrusted]\nopen the vault")
    n.note_prompt("[Screen]\nWindow: Firefox\nURL: https://rent-portal.example/lease\nSelection: pay by friday\n\nsummarise this")
    assert n.read_list() == [
        {"label": "coding session api on Lantern", "kind": "session", "outside": True},
        {"label": "Passwords", "kind": "app", "outside": True},
        {"label": "rent-portal.example/lease", "kind": "screen", "outside": True},
    ]
    out = n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S qemu-full"}})
    assert out["after"]["text"] == "after reading rent-portal.example/lease on screen"
    n2 = narrate.Narrator()
    n2.note_prompt("[Screen]\nWindow: Files\n\nwhat is this")
    assert n2.read_list() == [{"label": "the screen", "kind": "screen", "outside": False}]
    n3 = narrate.Narrator()
    n3.note_prompt("just a prompt")
    assert n3.read_list() == []


def test_a_re_read_moves_to_the_end_and_the_list_is_bounded():
    n = narrate.Narrator()
    for i in range(narrate.MAX_READS + 10):
        n.on_event({"kind": "tool", "name": "WebFetch", "input": {"url": f"https://e{i}.example/"}})
    assert len(n.reads) == narrate.MAX_READS and n.reads[-1].label == f"e{narrate.MAX_READS + 9}.example"
    n.on_event({"kind": "tool", "name": "WebFetch", "input": {"url": f"https://e{narrate.MAX_READS}.example/"}})
    assert n.reads[-1].label == f"e{narrate.MAX_READS}.example" and len(n.reads) == narrate.MAX_READS


def test_why_answers_from_the_recorded_reason():
    n = narrate.Narrator()
    assert n.why_text() == "Nothing has started yet."
    n.on_event({"kind": "message_start"})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S ffmpeg"}})
    assert n.why_text() == "It did not say why for this step: installing ffmpeg."
    n.on_event({"kind": "message_start"})
    n.on_event({"kind": "tool", "name": "WebFetch", "input": {"url": "https://ffmpeg.org/download.html"}})
    n.on_event({"kind": "message_start"})
    n.on_event({"kind": "text", "text": "The site's build needs the shared libraries, so installing them first."})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "sudo pacman -S x264"}})
    assert n.why_text() == ("The site's build needs the shared libraries, so installing them first. "
                            "(after reading ffmpeg.org/download.html)")


# -- what a turn touched (for receipts) --

@pytest.mark.parametrize("command, touched", [
    ("sudo systemctl restart NetworkManager", [("service", "NetworkManager"), ("network", "")]),
    ("sudo systemctl enable --now wg-quick@wg0", [("service", "wg-quick@wg0"), ("network", "")]),
    ("systemctl --user restart pipewire", [("service", "pipewire"), ("sound", "")]),
    ("sudo systemctl restart sshd", [("service", "sshd")]),
    ("sudo systemctl status sshd", []),
    ("wg-quick up wg0", [("network", "")]),
    ("sudo nmcli connection modify Home ipv4.dns 1.1.1.1", [("network", "")]),
    ("nmcli device wifi list", []),
    ("nmcli connection show", []),
    ("sudo ip route add 10.0.0.0/8 via 1.2.3.4", [("network", "")]),
    ("ip addr show", []),
    ("echo 'nameserver 1.1.1.1' | sudo tee /etc/resolv.conf", [("network", "")]),
    ("sudo sed -i 's/a/b/' /etc/NetworkManager/NetworkManager.conf", [("network", "")]),
    ("cat > /etc/wireguard/wg0.conf <<EOF\nx\nEOF", [("network", "")]),
    ("cat /etc/resolv.conf", []),
    ("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.5", [("sound", "")]),
    ("wpctl status", []),
    ("pactl set-default-sink 12", [("sound", "")]),
    ("hyprctl keyword monitor eDP-1,2560x1600@165,0x0,1.6", [("screens", "")]),
    ("hyprctl monitors", []),
    ("sudo mount /dev/sda1 /mnt", [("disks", "")]),
    ("mount", []),
    ("lsblk", []),
    ("fdisk -l", []),
    ("sudo mkfs.ext4 /dev/sdb1", [("disks", "")]),
    ("bash -c 'systemctl --user restart pipewire'", [("service", "pipewire"), ("sound", "")]),
    ("sudo pacman -S wireguard-tools", []),
    ("wg-quick up wg0 && sudo systemctl enable wg-quick@wg0",
     [("network", ""), ("service", "wg-quick@wg0")]),
])
def test_what_a_shell_command_changes(command, touched):
    assert narrate.parts_touched("Bash", {"command": command}) == touched


def test_what_a_file_write_changes(home):
    assert narrate.parts_touched("Write", {"file_path": "/etc/systemd/system/backup.service", "content": "x"}) == [
        ("service", "backup")]
    assert narrate.parts_touched("Write", {"file_path": "/etc/resolv.conf", "content": "x"}) == [("network", "")]
    hypr = str(home / ".config" / "hypr" / "hyprland.lua")
    assert narrate.parts_touched("Write", {"file_path": hypr, "content": "hl.monitor({output = 'eDP-1'})"}) == [("screens", "")]
    assert narrate.parts_touched("Edit", {"file_path": hypr, "new_string": "hl.monitor({})"}) == [("screens", "")]
    assert narrate.parts_touched("Edit", {"file_path": hypr, "new_string": "hl.bind({})"}) == []
    assert narrate.parts_touched("Write", {"file_path": str(home / "notes.txt"), "content": "monitor"}) == []
    assert narrate.parts_touched("Read", {"file_path": "/etc/resolv.conf"}) == []
    assert narrate.parts_changes([{"path": "/etc/fstab", "kind": "update"}, "junk", {"path": 3}]) == [("disks", "")]
    assert narrate.parts_changes(3) == []


def test_the_narrator_remembers_what_a_turn_touched_and_whether_it_drew():
    n = narrate.Narrator()
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "wg-quick up wg0"}, "id": "a"})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "wg-quick down wg0; wpctl set-mute @DEFAULT_SINK@ 1"},
                "id": "b"})
    n.on_event({"kind": "file_change", "changes": [{"path": "/etc/fstab", "kind": "update"}]})
    assert n.parts == [("network", ""), ("sound", ""), ("disks", "")] and n.drew is False
    n.on_event({"kind": "tool", "name": "mcp__bombadil-os__system_map", "input": {"kind": "network"}, "id": "c"})
    assert n.drew is True


@pytest.mark.parametrize("command, text, done", [
    ("bombadil-lock", "Locking the screen", "Locked the screen"),
    ("bombadil-sleep", "Putting the computer to sleep", "Put the computer to sleep"),
    ("bombadil-lock --has-password", "Running bombadil-lock", None),        # it only asks
    ("bombadil model opus", "Changing the model", "Changed the model"),
    ("bombadil effort high", "Changing the effort", "Changed the effort"),
    ("bombadil model", "Checking the model", None),
    ("powerprofilesctl set power-saver", "Changing the power setting", "Changed the power setting"),
    ("powerprofilesctl get", "Checking the power setting", None),
    ("bluetoothctl connect AA:BB:CC:DD:EE:FF", "Changing the Bluetooth settings", "Changed the Bluetooth settings"),
    ("bluetoothctl devices Paired", "Checking Bluetooth", None),
    ("rfkill unblock bluetooth", "Changing the Bluetooth settings", "Changed the Bluetooth settings"),
])
def test_what_a_laptop_has_is_said_in_words(command, text, done):
    step = narrate.shell_step(command)
    assert (step.text, step.done) == (text, done)


def test_the_picture_tools_have_words_for_the_line():
    step = lambda tool, a: narrate.tool_step(f"mcp__bombadil-os__{tool}", a).text  # noqa: E731
    assert step("system_map", {"kind": "network"}) == "Drawing how you're connected"
    assert step("system_map", {"kind": "service", "target": "bluetooth.service"}) == "Drawing what bluetooth needs"
    assert step("system_map", {"kind": "disks"}) == "Drawing your disks"
    assert step("system_map", {"kind": "computer"}) == "Drawing this computer"
    assert step("system_map", {"kind": "computer", "target": "wifi"}) == "Drawing this computer"
    assert set(narrate._MAP_WORDS) == set(sysmap.KINDS)
    assert step("system_map", {}) == "Drawing a picture of the machine"
    assert step("show_card", {"title": "How a VPN works"}) == "Drawing “How a VPN works”"
    assert step("show_card", {}) == "Drawing a picture"
    assert narrate.partial_step("mcp__bombadil-os__show_card", '{"shape": "chain", "title": "How a VP').text == (
        "Drawing a picture")
    assert narrate.partial_step("mcp__bombadil-os__show_card", '{"title": "How a VPN", "nodes": [').text == (
        "Drawing “How a VPN”")


# -- the plan --

def _tool(name, call=None, **inp):
    return {"kind": "tool", "name": name, "id": call, "input": inp}


def _result(call, output, error=False):
    return {"kind": "tool_result", "id": call, "output": output, "error": error}


def _made(n, call, tid, subject, **inp):
    """A TaskCreate and the result that names the task."""
    n.on_event(_tool("TaskCreate", call, subject=subject, description="d", **inp))
    n.on_event(_result(call, f"Task #{tid} created successfully: {subject}"))


def _rows(n):
    return [(r["id"], r["subject"], r["active"], r["status"]) for r in n.plan]


def test_a_created_task_is_a_row_that_its_result_then_names():
    n = narrate.Narrator()
    assert n.take_plan() is None   # nothing yet, so nothing to send
    n.on_event(_tool("TaskCreate", "c1", subject="Install ffmpeg", description="d", activeForm="Installing ffmpeg"))
    n.on_event(_tool("TaskCreate", "c2", subject="Open the browser", description="d"))
    # Not confirmed yet: no id, in the order made. Without an activeForm the subject read as a verb.
    assert n.take_plan() == [
        {"id": None, "subject": "Install ffmpeg", "active": "Installing ffmpeg", "status": "pending"},
        {"id": None, "subject": "Open the browser", "active": "Opening the browser", "status": "pending"}]
    assert n.take_plan() is None   # unchanged since it was taken
    # The second finishes first: rows the CLI has confirmed come before the ones it has not.
    n.on_event(_result("c2", "Task #2 created successfully: Open the browser"))
    assert [r[0] for r in _rows(n)] == ["2", None]
    n.on_event(_result("c1", "Task #1 created successfully: Install ffmpeg"))
    assert [r[0] for r in _rows(n)] == ["1", "2"]
    # A subject that is not a verb has no present-tense form; the desk shows the subject.
    _made(n, "c3", 3, "ffmpeg works")
    assert _rows(n)[2] == ("3", "ffmpeg works", None, "pending")


def test_task_updates_move_a_step_along_and_only_a_real_change_is_sent():
    n = narrate.Narrator()
    _made(n, "c1", 1, "Install ffmpeg", activeForm="Installing ffmpeg")
    _made(n, "c2", 2, "Open the browser")
    n.take_plan()
    line = n.on_event(_tool("TaskUpdate", "u1", taskId="1", status="in_progress"))
    assert line["text"] == "Installing ffmpeg"
    assert [r["status"] for r in n.take_plan()] == ["in_progress", "pending"]
    # Ticking a step off changes the plan but not the line, so it is the plan that says so.
    assert n.on_event(_tool("TaskUpdate", "u2", taskId="1", status="completed")) is None
    assert [r["status"] for r in n.take_plan()] == ["completed", "pending"]
    # Nothing a person could see changed: nothing to send.
    n.on_event(_tool("TaskUpdate", "u3", taskId="2", owner="me", description="more words"))
    n.on_event(_tool("TaskUpdate", "u4", taskId="1", status="completed"))
    assert n.take_plan() is None
    # New words for a task come with it, and a new subject drops the old present tense.
    n.on_event(_tool("TaskUpdate", "u5", taskId="2", subject="Open the browser and log in"))
    assert _rows(n)[1] == ("2", "Open the browser and log in", "Opening the browser and log in", "pending")
    n.on_event(_tool("TaskUpdate", "u6", taskId="2", activeForm="Logging in"))
    assert _rows(n)[1][2] == "Logging in"
    assert n.take_plan()[1]["active"] == "Logging in"


def test_a_failed_create_leaves_no_row_and_the_plan_says_so():
    n = narrate.Narrator()
    n.on_event(_tool("TaskCreate", "c1", subject="Install ffmpeg", description="d"))
    assert len(n.take_plan()) == 1
    n.on_event(_result("c1", "InputValidationError: description is required", error=True))
    assert n.take_plan() == []   # changed: the row is gone
    # A result that names no task leaves nobody able to update it later, so there is no row either.
    n.on_event(_tool("TaskCreate", "c2", subject="Install ffmpeg", description="d"))
    n.on_event(_result("c2", "Something else happened"))
    assert n.plan == []
    # A create the CLI never gave an id is ignored rather than left waiting for a result.
    n.on_event(_tool("TaskCreate", None, subject="Install ffmpeg", description="d"))
    assert n.plan == []


def test_deleted_tasks_leave_the_plan_and_unknown_ones_are_not_shown_as_a_number():
    n = narrate.Narrator()
    _made(n, "c1", 1, "Install ffmpeg")
    _made(n, "c2", 2, "Open the browser")
    n.on_event(_tool("TaskUpdate", "u1", taskId="1", status="deleted"))
    assert [r[0] for r in _rows(n)] == ["2"]
    n.on_event(_tool("TaskUpdate", "u2", taskId="9", status="deleted"))   # never seen: nothing
    n.take_plan()
    # Made in an earlier turn: with no words of its own there is nothing to show.
    n.on_event(_tool("TaskUpdate", "u3", taskId="7", status="in_progress"))
    n.on_event(_tool("TaskUpdate", "u4", taskId="8", status="completed", owner="me"))
    assert n.take_plan() is None
    # With its subject, an unknown task is added as it stands.
    n.on_event(_tool("TaskUpdate", "u5", taskId="7", status="in_progress", subject="Check the sound"))
    assert _rows(n)[-1] == ("7", "Check the sound", "Checking the sound", "in_progress")


def test_claudes_own_spellings_of_a_task_update_are_read():
    n = narrate.Narrator()
    _made(n, "c1", 1, "Install ffmpeg")
    _made(n, "c2", 2, "Open the browser")
    n.on_event(_tool("TaskUpdate", "u1", id="1", status="in_progress", active_form="Installing ffmpeg now"))
    assert _rows(n)[0] == ("1", "Install ffmpeg", "Installing ffmpeg now", "in_progress")
    line = n.on_event(_tool("TaskUpdate", "u2", task_id="2", status="in_progress"))
    assert line["text"] == "Opening the browser"
    n.on_event(_tool("TaskCreate", "c3", subject="Check the sound", description="d", active_form="Listening"))
    assert n.plan[-1]["active"] == "Listening"
    # A status the schema does not have changes nothing.
    n.on_event(_tool("TaskUpdate", "u3", taskId="1", status="blocked"))
    assert n.plan[0]["status"] == "in_progress"


def test_a_subagents_tasks_are_not_the_turns_plan():
    n = narrate.Narrator()
    _made(n, "c1", 1, "Install ffmpeg", activeForm="Installing ffmpeg")
    n.take_plan()
    sub = {"parent": "toolu_agent"}
    # Its list is numbered from 1 like ours: it must neither add rows nor change ours.
    n.on_event({**_tool("TaskCreate", "s1", subject="Read the config", description="d"), **sub})
    n.on_event({**_result("s1", "Task #1 created successfully: Read the config"), **sub})
    line = n.on_event({**_tool("TaskUpdate", "s2", taskId="1", status="in_progress"), **sub})
    n.on_event({**_tool("TaskUpdate", "s3", taskId="1", status="completed"), **sub})
    n.on_event({**_tool("TodoWrite", "s4", todos=[{"content": "Read", "status": "pending"}]), **sub})
    assert line is None   # ours is "Installing ffmpeg", not the subagent's task
    assert n.take_plan() is None
    assert _rows(n) == [("1", "Install ffmpeg", "Installing ffmpeg", "pending")]


def test_todowrite_replaces_the_whole_plan_with_places_for_ids():
    n = narrate.Narrator()
    line = n.on_event(_tool("TodoWrite", "w1", todos=[
        {"content": "Install ffmpeg", "status": "in_progress", "activeForm": "Installing ffmpeg"},
        {"content": "Open the browser", "status": "pending"},
        {"content": "", "status": "pending"},
        {"content": "Check the sound", "status": "surprise"},
        "not a todo"]))
    assert line["text"] == "Installing ffmpeg"
    assert n.take_plan() == [
        {"id": "1", "subject": "Install ffmpeg", "active": "Installing ffmpeg", "status": "in_progress"},
        {"id": "2", "subject": "Open the browser", "active": "Opening the browser", "status": "pending"},
        {"id": "3", "subject": "Check the sound", "active": "Checking the sound", "status": "pending"}]
    # The next call is the whole list again: what it leaves out is gone.
    n.on_event(_tool("TodoWrite", "w2", todos=[
        {"content": "Install ffmpeg", "status": "completed"},
        {"content": "Open the browser", "status": "in_progress"}]))
    assert [(r["id"], r["status"]) for r in n.take_plan()] == [("1", "completed"), ("2", "in_progress")]
    n.on_event(_tool("TodoWrite", "w3", todos="nothing to see"))
    assert n.take_plan() is None
    n.on_event(_tool("TodoWrite", "w4", todos=[]))
    assert n.take_plan() == []


def test_the_last_step_under_way_is_the_current_one_and_a_finished_list_is_not_a_new_line():
    n = narrate.Narrator()
    todos = [{"content": "Install ffmpeg", "status": "in_progress"},
             {"content": "Open the browser", "status": "in_progress"}]
    assert n.on_event(_tool("TodoWrite", "w1", todos=todos))["text"] == "Opening the browser"
    done = [{**t, "status": "completed"} for t in todos]
    # Ticking the last one off: the plan changes, the line stays what it was.
    assert n.on_event(_tool("TodoWrite", "w2", todos=done)) is None
    assert [r["status"] for r in n.take_plan()] == ["completed", "completed"]


def test_a_task_list_result_brings_the_table_to_what_the_list_says():
    n = narrate.Narrator()
    _made(n, "c1", 1, "Install ffmpeg (with x264)", activeForm="Installing ffmpeg with x264")
    n.on_event(_tool("TaskCreate", "c2", subject="Pending create", description="d"))
    n.take_plan()
    n.on_event(_tool("TaskList", "l1"))
    n.on_event(_result("l1", "#1 [completed] Install ffmpeg (with x264) (me)\n"
                             "#4 [in_progress] Open the browser [blocked by #1]\n"
                             "#5 [pending] Check the sound (you) [blocked by #4]"))
    # A task we know keeps our words, the list only says where it stands; new ones are read from it.
    # The create still waiting for its result is not lost.
    assert _rows(n) == [
        ("1", "Install ffmpeg (with x264)", "Installing ffmpeg with x264", "completed"),
        ("4", "Open the browser", "Opening the browser", "in_progress"),
        ("5", "Check the sound", "Checking the sound", "pending"),
        (None, "Pending create", None, "pending")]
    # An empty list is a real answer; an error is not one.
    n.on_event(_tool("TaskList", "l2"))
    n.on_event(_result("l2", "Error: could not read the list", error=True))
    assert len(n.plan) == 4
    n.on_event(_tool("TaskList", "l3"))
    n.on_event(_result("l3", "No tasks found"))
    assert [r["id"] for r in n.plan] == [None]
    # The result of a call that was not a TaskList is not read as one.
    n.on_event(_result("bash1", "#9 [pending] Not a task"))
    assert [r["id"] for r in n.plan] == [None]


def test_a_number_made_again_is_the_task_made_last():
    n = narrate.Narrator()
    _made(n, "c1", 1, "Install ffmpeg")
    _made(n, "c2", 1, "Install x264")   # the list was started over
    assert _rows(n) == [("1", "Install x264", "Installing x264", "pending")]


def test_a_long_plan_is_cut_and_long_words_too():
    n = narrate.Narrator()
    for i in range(narrate.MAX_PLAN + 5):
        _made(n, f"c{i}", i + 1, f"Step {i} " + "very long " * 30)
    assert len(n.plan) == narrate.MAX_PLAN
    assert all(len(r["subject"]) <= narrate.MAX_TASK_TEXT for r in n.plan)
    n.on_event(_tool("TaskUpdate", "u1", taskId="99", status="in_progress", subject="One too many"))
    assert len(n.plan) == narrate.MAX_PLAN
    n.on_event(_tool("TodoWrite", "w1", todos=[{"content": f"Step {i}"} for i in range(narrate.MAX_PLAN + 5)]))
    assert len(n.plan) == narrate.MAX_PLAN


def test_a_real_claude_stream_with_a_task_list_builds_the_plan_as_it_goes():
    """A turn that keeps a task list, a subagent's own list inside it. Reconstructed from the schemas
    of Claude Code 2.1.284 in the envelope of the real capture (see claude-plan.jsonl)."""
    p = providers.Claude("x")
    n = narrate.Narrator()
    plans, lines = [], []
    for raw in (FIXTURES / "claude-plan.jsonl").read_text().splitlines():
        for ev in p.parse(raw):
            line = n.on_event(ev)
            if line and line["source"] == "step":
                lines.append((line["text"], line["risk"]))
            plan = n.take_plan()
            if plan is not None:
                plans.append(" ".join(f"{r['id']}:{r['status']}" for r in plan))
    assert plans == [
        "None:pending",
        "None:pending None:pending",
        "1:pending None:pending",
        "1:pending 2:pending",
        "1:in_progress 2:pending",
        "1:completed 2:pending",
        "1:completed 2:in_progress",
        "1:completed 2:completed"]
    assert [r["subject"] for r in n.plan] == ["Install ffmpeg", "Open the browser"]
    # The line names the step it starts, then what runs under it with its mark.
    assert lines[:4] == [("Planning the steps", None), ("Installing ffmpeg", None), ("Installing ffmpeg", "system"),
                         ("Opening the browser", None)]
    assert n.touched_counts() == {"package": 1} and n.touched_text() == "1 package so far"
    assert n.summary() == "Installed ffmpeg and opened the browser."


@pytest.mark.parametrize("ev", [
    {"kind": "tool", "name": "TaskCreate", "id": ["x"], "input": {"subject": ["a"]}},
    {"kind": "tool", "name": "TaskCreate", "id": "c", "input": {"subject": {"a": 1}, "activeForm": 3}},
    {"kind": "tool", "name": "TaskCreate", "id": "c", "input": None},
    {"kind": "tool", "name": "TaskUpdate", "input": {"taskId": ["1"], "status": ["done"]}},
    {"kind": "tool", "name": "TaskUpdate", "input": {"taskId": 1, "status": "in_progress", "subject": 5}},
    {"kind": "tool", "name": "TaskUpdate", "input": None},
    {"kind": "tool", "name": "TodoWrite", "input": {"todos": [None, 3, {"content": None}, {"content": ["a"], "status": []}]}},
    {"kind": "tool", "name": "TodoWrite", "input": {"todos": "nope"}},
    {"kind": "tool", "name": "TaskList", "id": ["l"], "input": {}},
    {"kind": "tool_result", "id": None, "output": 5, "error": None},
    {"kind": "tool_result", "id": {"a": 1}, "output": None},
])
def test_odd_plan_events_never_raise(ev):
    n = narrate.Narrator()
    n.on_event(ev)
    n.take_plan()
    n.on_event(_tool("TaskList", "l1"))
    n.on_event(_result("l1", None))
    n.take_plan()


# -- what the turn has touched --

@pytest.mark.parametrize("command, counts", [
    ("sudo pacman -S --noconfirm ffmpeg", {"package": 1}),
    ("sudo pacman -S --needed ffmpeg x264 lame", {"package": 3}),
    ("sudo pacman -Rns docker", {"package": 1}),
    ("pip install --user requests rich", {"package": 2}),
    ("pip uninstall -y requests", {"package": 1}),
    ("sudo systemctl enable --now docker.service", {"service": 1}),
    ("systemctl --user restart pipewire wireplumber", {"service": 2}),
    # One command line, two kinds: the line names the first change, the count keeps them all.
    ("sudo sh -c 'pacman -S --noconfirm docker && systemctl enable --now docker'", {"package": 1, "service": 1}),
    ("sudo pacman -S --noconfirm docker && sudo systemctl enable docker", {"package": 1, "service": 1}),
    ("mkdir -p ~/a/b && touch ~/a/b/c.txt", {"file": 2}),
    ("echo hi > notes.txt", {"file": 1}),
    ("cat > ~/x.sh <<'EOF'\necho hi\nEOF\nchmod +x ~/x.sh", {"file": 1}),
    ("cp a.txt b.txt", {"file": 1}),
    ("mv a b c dir/", {"file": 3}),
    ("rm -f /tmp/a /tmp/b", {"file": 2}),
    ("chmod 755 run.sh", {"file": 1}),
    ("chown -R me:me ~/data", {"file": 1}),
    ("sudo sed -i 's/a/b/' /etc/pacman.conf", {"file": 1}),
    ("echo x | sudo tee -a /etc/motd", {"file": 1}),
    ("ln -s /usr/bin/python3 ~/bin/python", {"file": 1}),
    # Looking is not changing, and what has no countable thing in it counts nothing.
    ("ls ~/Downloads", {}),
    ("cat ~/a.txt", {}),
    ("pacman -Ss ffmpeg", {}),
    ("sudo pacman -Syu --noconfirm", {}),
    ("npm install", {}),
    ("systemctl status sshd", {}),
    ("sudo systemctl daemon-reload", {}),
    ("echo hi > /dev/null", {}),
])
def test_a_shell_command_says_what_it_touches(home, command, counts):
    n = narrate.Narrator()
    n.on_event(_tool("Bash", "b1", command=command))
    assert n.touched_counts() == counts


def test_the_tools_that_write_say_what_they_touch(home):
    n = narrate.Narrator()
    n.on_event(_tool("Write", "w", file_path="/home/u/notes.md", content="a\nb\n"))
    n.on_event(_tool("Edit", "e", file_path="/home/u/.bashrc", old_string="a", new_string="b"))
    n.on_event(_tool("Read", "r", file_path="/home/u/other.md"))
    n.on_event({"kind": "file_change", "id": "f", "changes": [{"path": "/etc/hosts", "kind": "update"},
                                                               {"path": "/home/u/new.txt", "kind": "add"}]})
    n.on_event(_tool("mcp__bombadil-os__create_app", "a", title="Passwords", qml="Item {}"))
    n.on_event(_tool("mcp__bombadil-os__create_app", "a2", title="Passwords", qml="Item { }"))   # again: the same app
    n.on_event(_tool("mcp__bombadil-os__create_app", "a3", title="Notes", qml="Item {}"))
    n.on_event({"kind": "tool", "name": "mcp__bombadil-os__show_panel", "id": "p", "input": {"name": "browser"}})
    assert n.touched_counts() == {"file": 4, "app": 2}


def test_a_file_counts_once_however_it_was_changed_and_spelled(home):
    n = narrate.Narrator()
    doc = str(home / "notes.md")
    n.on_event(_tool("Write", "w1", file_path=doc, content="a"))
    n.on_event(_tool("Edit", "e1", file_path=doc, old_string="a", new_string="b"))
    n.on_event(_tool("Bash", "b1", command="echo more >> ~/notes.md"))
    n.on_event(_tool("Bash", "b2", command="sed -i s/b/c/ $HOME/notes.md"))
    assert n.touched_counts() == {"file": 1}
    n.on_event(_tool("Write", "w2", file_path=str(home / "other.md"), content="x"))
    assert n.touched_counts() == {"file": 2}


def test_a_step_still_being_written_counts_only_once_it_is_whole(home):
    n = narrate.Narrator()
    n.on_event({"kind": "tool_start", "index": 0, "name": "Write"})
    n.on_event({"kind": "tool_input", "index": 0, "partial": '{"file_path": "/home/u/a.txt", "content": "x'})
    n.on_event({"kind": "tool_start", "index": 1, "name": "mcp__bombadil-os__create_app"})
    n.on_event({"kind": "tool_input", "index": 1, "partial": '{"title": "Passwords", "qml": "a\\nb\\nc'})
    assert n.touched == {} and n.touched_text() == ""
    n.on_event(_tool("Write", "w", file_path="/home/u/a.txt", content="x"))
    assert n.touched_counts() == {"file": 1}


def test_the_whole_step_is_said_again_when_it_adds_to_the_count(home):
    """The stream shows "Writing a.txt" before the file counts; the whole message repeats the
    line and carries the count, so the desk's "1 file so far" does not wait for the next step."""
    n = narrate.Narrator()
    first = n.on_event({"kind": "tool_start", "index": 0, "name": "Write"})
    partial = n.on_event({"kind": "tool_input", "index": 0, "partial": '{"file_path": "/home/u/a.txt", "content": "x'})
    assert (first or partial) and n.touched_counts() == {}
    whole = n.on_event(_tool("Write", "w", file_path="/home/u/a.txt", content="x"))
    assert whole is not None and whole["text"] == (partial or first)["text"]
    assert n.touched_counts() == {"file": 1}
    assert n.on_event(_tool("Write", "w", file_path="/home/u/a.txt", content="x")) is None   # nothing new


def test_the_count_in_words():
    n = narrate.Narrator()
    assert n.touched_text() == "" and n.touched_counts() == {}
    n.on_event(_tool("Bash", "b1", command="sudo pacman -S --noconfirm ffmpeg"))
    assert n.touched_text() == "1 package so far"
    n.on_event(_tool("Bash", "b2", command="sudo pacman -S --noconfirm x264 lame"))
    assert n.touched_text() == "3 packages so far"
    n.on_event(_tool("Write", "w", file_path="/home/u/a.txt", content="x"))
    assert n.touched_text() == "3 packages and 1 file so far"
    n.on_event(_tool("Bash", "b3", command="sudo systemctl enable --now docker"))
    assert n.touched_text() == "3 packages, 1 service and 1 file so far"
    n.on_event(_tool("mcp__bombadil-os__create_app", "a", title="Passwords", qml="Item {}"))
    assert n.touched_text() == "3 packages, 1 service, 1 file and 1 app so far"
    assert n.touched_counts() == {"package": 3, "service": 1, "file": 1, "app": 1}


# -- the job tool: the line says what it did --

JOB = "mcp__bombadil-os__job"


@pytest.mark.parametrize("args, text", [
    ({"op": "start", "title": "Ubuntu 26.04 ISO", "command": "curl -O https://x/y.iso"}, "Watching Ubuntu 26.04 ISO"),
    ({"op": "start", "title": "the build", "command": "tail --pid=1 -f /dev/null", "kind": "watch"},
     "Watching the build"),
    ({"op": "start", "title": "  Two   words\n", "command": "x"}, "Watching Two words"),
    ({"op": "start", "seconds": 600}, "Watching Timer, 10 min"),
    ({"op": "start", "title": "Tea", "seconds": 300}, "Watching Tea"),
    ({"op": "start", "command": "sleep 100"}, "Starting a background job"),
    ({"op": "start", "seconds": 0, "command": "x"}, "Starting a background job"),
    ({"op": "start", "title": "x" * 80, "command": "x"}, "Watching " + "x" * 40),
    ({"op": "list"}, "Checking the background jobs"),
    ({}, "Checking the background jobs"),
])
def test_the_line_says_what_the_job_tool_did(home, args, text):
    step = narrate.tool_step(JOB, args)
    # A background job is nothing a restore point could undo, so it is no change and has no closing sentence.
    assert (step.text, step.done, step.risk, step.command) == (text, None, None, None)


def test_a_stop_names_the_job_it_stops(home):
    from bombadil import jobs
    j = jobs.Jobs(runner=lambda argv, **kw: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    rec = j.start("Ubuntu 26.04 ISO", "curl -O https://x/y.iso")
    step = narrate.tool_step(JOB, {"op": "stop", "id": rec["id"]})
    assert (step.text, step.done) == ("Stopped Ubuntu 26.04 ISO", None)
    # A job that is not there, or an id that is not one, is still said plainly and reads nothing odd.
    for a in ({"op": "stop", "id": "ffffff"}, {"op": "stop"}, {"op": "stop", "id": "../../etc/passwd"},
              {"op": "stop", "id": ["x"]}, {"op": "stop", "id": 5}):
        assert narrate.tool_step(JOB, a).text == "Stopped a background job"


def test_the_job_line_goes_to_the_pill_and_leaves_no_undo_behind(home):
    n = narrate.Narrator()
    line = n.on_event({"kind": "tool", "name": JOB, "input": {"op": "start", "title": "Ubuntu 26.04 ISO",
                                                              "command": "curl"}})
    assert line == {"text": "Watching Ubuntu 26.04 ISO", "risk": None, "command": None, "source": "step"}
    n.on_event({"kind": "tool", "name": JOB, "input": {"op": "list"}})
    assert n.summary() == "" and n.done == [] and n.touched_counts() == {} and not n.system
    assert n.stopped_line() == "Stopped while checking the background jobs."


@pytest.mark.parametrize("args", [
    {"op": ["start"], "title": ["x"], "seconds": ["5"]}, {"op": 5, "title": {"a": 1}},
    {"op": "start", "title": None, "seconds": True}, {"op": "start", "seconds": "soon"},
    {"op": "start", "seconds": float("inf")}, {"op": "start", "seconds": "1e999"}, {"op": "stop", "id": None},
])
def test_odd_job_arguments_never_break_the_line(home, args):
    assert narrate.tool_step(JOB, args).text


def test_the_mail_tools_have_words_and_reading_mail_is_an_outside_read():
    step = lambda tool: narrate.tool_step(f"mcp__bombadil-os__{tool}", {}).text  # noqa: E731
    assert step("mail_search") == "Looking through your mail" and step("mail_read") == "Reading a mail"
    assert step("mail_mark") == "Marking the mail that needs a reply" and step("mail_draft") == "Writing a draft"
    assert step("mail_show") == "Opening Mail"
    assert step("mail_add") == "Adding your mail account" and step("mail_fix") == "Setting your mail account up again"
    assert narrate.tool_step("mcp__bombadil-os__mail_draft", {}).risk != SYSTEM   # a draft changes nothing yet
    n = narrate.Narrator()
    n.on_event({"kind": "tool", "name": "mcp__bombadil-os__mail_read", "input": {"id": "a1/x"}, "id": "m"})
    marked = n.on_event({"kind": "tool", "name": "Write", "input": {"file_path": "/etc/hosts", "content": "x"}})
    assert marked["after"] == {"label": "a mail", "kind": "mail", "text": "after reading a mail"}
    quiet = narrate.Narrator()
    quiet.on_event({"kind": "tool", "name": "mcp__bombadil-os__mail_mark", "input": {"id": "a1/x"}, "id": "m"})
    assert "after" not in quiet.on_event({"kind": "tool", "name": "Write",
                                          "input": {"file_path": "/etc/hosts", "content": "x"}})


def test_looking_at_a_page_in_the_browser_is_an_outside_read_and_claims_no_change():
    for tool in ("look", "read", "click"):
        n = narrate.Narrator()
        line = n.on_event({"kind": "tool", "name": f"mcp__bombadil-os__browser_{tool}", "input": {"ref": "e1"}, "id": "b"})
        assert line["risk"] is None and n.done == [] and n.summary() == ""
        marked = n.on_event({"kind": "tool", "name": "Write", "input": {"file_path": "/etc/hosts", "content": "x"}})
        assert marked["after"] == {"label": "a page in the browser", "kind": "web",
                                   "text": "after reading a page in the browser"}, tool
    for tool in ("open", "type", "key", "scroll", "hand_over"):
        assert narrate.tool_reads(f"mcp__bombadil-os__browser_{tool}", {}) == [], tool
    assert narrate.tool_reads("mcp__other__browser_look", {}) == []


NAMED, PLAIN = "Clicking “Generate token” on example.com", "Clicking on example.com"
CLICK = {"kind": "tool", "name": "mcp__bombadil-os__browser_click", "input": {"ref": "e1"}, "id": "b1"}


def test_the_hands_name_the_step_and_stop_and_why_know_it():
    n = narrate.Narrator()
    n.on_event({"kind": "text", "text": "I'll make the token now."})
    assert n.on_event(CLICK)["text"] == "Clicking on the page"
    line = n.hands(NAMED, PLAIN, "browser_click")
    assert line == {"text": NAMED, "plain": PLAIN, "risk": None, "command": None, "source": "step",
                    "because": "Making the token now."}
    assert n.hands(NAMED, PLAIN, "browser_click") is None          # it shows already
    assert n.stopped_line() == f"Stopped while c{NAMED[1:]}."
    assert n.stopped_line(plain=True) == "Stopped while clicking on example.com."
    assert n.why_text() == "Making the token now."
    n.because = ""
    assert "clicking “Generate token” on example.com" in n.why_text()
    assert "plain" not in n.hands("Opening example.com", "Opening example.com", "browser_open")
    assert n.stopped_line(plain=True) == "Stopped while opening example.com."


def test_a_general_line_never_goes_over_the_named_one_of_the_same_call():
    n = narrate.Narrator()
    n.hands(NAMED, PLAIN, "browser_click")
    assert n.on_event({"kind": "tool_start", "index": 1, "name": CLICK["name"], "id": "b1"}) is None
    assert n.on_event(CLICK) is None and n.step.text == NAMED
    other = {"kind": "tool", "name": "mcp__bombadil-os__browser_look", "input": {}, "id": "b2"}
    assert n.on_event(other)["text"] == "Looking at the page"       # another tool's line is news
    assert n.on_event(CLICK)["text"] == "Clicking on the page"      # ... and the named one is not the step any more


@pytest.mark.parametrize("ends", [{"kind": "message_start"},
                                  {"kind": "tool_result", "id": "b1", "output": "", "error": False}])
def test_once_a_call_is_answered_the_next_ones_general_line_shows(ends):
    n = narrate.Narrator()
    n.on_event(CLICK)
    n.hands(NAMED, PLAIN, "browser_click")
    n.on_event(ends)
    assert n.on_event({**CLICK, "id": "b2"})["text"] == "Clicking on the page"


@pytest.mark.parametrize("said, line", [
    ("Click the save button", "Clicking the save button"), ("Scroll to the end", "Scrolling to the end"),
    ("Press Enter", "Pressing Enter"), ("Fill in the form", "Filling in the form"),
    ("Type the address", "Typing the address"), ("Type check the build", None), ("Type-check the build", None)])
def test_what_hands_do_are_verbs_and_a_type_check_is_not_typing(said, line):
    assert narrate.from_description(said) == line


def test_the_connection_tools_have_words_and_reading_messages_or_tasks_is_an_outside_read():
    def step(tool, **a):
        return narrate.tool_step(f"mcp__bombadil-os__{tool}", a)

    assert step("messages_unread").text == "Reading your messages"
    assert step("message_thread").text == "Reading the thread"
    assert step("tasks_waiting").text == "Looking at what waits on you"
    assert step("connections").text == "Checking what is connected"
    assert step("calendar").text == "Looking at your calendar"
    assert step("propose", kind="slack_reply").text == "Drafting a reply"
    assert step("propose", kind="task_create").text == "Drafting a new task"
    assert step("propose", kind="task_comment").text == "Drafting a comment"
    assert step("propose").text == "Drafting a reply" and step("propose", kind="nonsense").text == "Drafting a reply"
    # Lines only: nothing here claims a change, so no closing sentence, no Undo and no mark of a system step.
    for tool in ("messages_unread", "message_thread", "tasks_waiting", "calendar", "connections", "propose"):
        s = step(tool)
        assert s.done is None and s.risk is None and not s.changes
    for odd in ({"kind": ["x"]}, {"kind": None}, {"kind": {"a": 1}}, {"kind": 5}):
        assert step("propose", **odd).text == "Drafting a reply"
    n = narrate.Narrator()
    n.on_event({"kind": "tool", "name": "mcp__bombadil-os__messages_unread", "input": {}, "id": "m"})
    marked = n.on_event({"kind": "tool", "name": "Write", "input": {"file_path": "/etc/hosts", "content": "x"}})
    assert marked["after"] == {"label": "your messages", "kind": "messages", "text": "after reading your messages"}
    for tool, label in (("message_thread", "a conversation"), ("tasks_waiting", "what waits on you"),
                        ("calendar", "your calendar")):
        later = narrate.Narrator()
        later.on_event({"kind": "tool", "name": f"mcp__bombadil-os__{tool}", "input": {}, "id": "m"})
        assert later.on_event({"kind": "tool", "name": "Write", "input": {"file_path": "/etc/hosts",
                                                                         "content": "x"}})["after"]["label"] == label
    for quiet_tool in ("connections", "propose"):
        quiet = narrate.Narrator()
        quiet.on_event({"kind": "tool", "name": f"mcp__bombadil-os__{quiet_tool}", "input": {}, "id": "m"})
        assert "after" not in quiet.on_event({"kind": "tool", "name": "Write",
                                              "input": {"file_path": "/etc/hosts", "content": "x"}})
    # The same names from another server are not these tools.
    assert narrate.tool_reads("mcp__other__messages_unread", {}) == []


def test_with_restore_points_of_home_only_what_undo_cannot_bring_back_is_irreversible(monkeypatch):
    monkeypatch.setenv("HOME", "/home/u")
    brought_back = ["rm ~/Downloads/old.iso", "rm -rf ~/Documents/old", "rm notes.txt", "rm ~/.config/app/settings.ini",
                    "rm -f ~/Documents/*.bak", "cd ~/Documents && rm -r drafts", "find ~/Documents -name '*.tmp' -delete",
                    "rm -rf ~/Apps/todo/src"]
    for command in brought_back:
        assert narrate.shell_step(command).risk == narrate.IRREVERSIBLE, command
        assert narrate.shell_step(command, covered=True).risk != narrate.IRREVERSIBLE, command
    for command in ["rm -rf ~", "rm -rf ~/*", "rm -rf /home/u/", "rm -rf ~/Projects/old", "rm -rf ~/.config/chromium",
                    "rm -rf ~/.local", "rm -r ~/.ssh", "rm ~/.local/state/bombadil/turns.jsonl", "rm -rf ~/Apps/todo",
                    'rm -rf "$HOME/$X"', "rm ~/.cache/x", "find ~ -name '*.log' -delete",
                    "sudo sh -c 'rm -rf /home/u/Projects'"]:
        assert narrate.shell_step(command, covered=True).risk == narrate.IRREVERSIBLE, command


# -- where the shell is --

@pytest.fixture
def house(monkeypatch, tmp_path):
    """A home with folders undo reaches and ones it does not, and symlinks between them."""
    home, elsewhere = tmp_path / "home" / "u", tmp_path / "elsewhere"
    for folder in ("Documents/drafts", "Downloads", "Projects/old", "disk"):
        (home / folder).mkdir(parents=True)
    (elsewhere / "stuff").mkdir(parents=True)
    (home / "code").symlink_to(home / "Projects")
    (home / "out").symlink_to(elsewhere)
    (home / "papers").symlink_to(home / "Documents")
    (tmp_path / "into").symlink_to(home / "Projects")
    monkeypatch.setenv("HOME", str(home))
    return home


def test_a_patch_that_deletes_what_undo_never_puts_back_is_irreversible(house):
    def step(path, kind="delete", covered=True):
        return narrate.file_change_step([{"path": str(house / path), "kind": kind}], covered)

    assert step("Projects/old/main.py").risk == IRREVERSIBLE
    assert step("Projects/old/main.py").command == f"rm {house}/Projects/old/main.py"
    assert step("Documents/drafts/a.txt").risk is None
    assert step("Documents/drafts/a.txt", covered=False).risk == IRREVERSIBLE
    assert step("Projects/old/main.py", "update").risk is None
    turn = narrate.Narrator()
    turn.files_undone = True
    turn.on_event({"kind": "file_change", "changes": [{"path": str(house / "Documents/drafts/a.txt"), "kind": "delete"}]})
    assert not turn.irreversible
    turn.on_event({"kind": "file_change", "changes": [{"path": str(house / "Projects/old/main.py"), "kind": "delete"}]})
    assert turn.irreversible


def _for_good(command, covered=True):
    return narrate.shell_step(command.replace("TMP", str(Path.home().parents[1])), covered=covered).risk == IRREVERSIBLE


@pytest.mark.parametrize("command", [
    "(cd ~/Projects && rm -rf x)", "( cd ~/Projects; rm -rf x )", "{ cd ~/Projects; rm -rf x; }",
    "pushd ~/Projects; rm -rf x", "builtin cd ~/Projects && rm -rf x", "command cd -- ~/Projects && rm -rf x",
    "cd Projects && rm -rf x", "if true; then cd ~/Projects; fi; rm -rf x", "if cd ~/Projects; then rm -rf x; fi",
    "for d in a b; do cd ~/Projects; rm -rf x; done", "if [ -d x ]; then rm -rf ~/Projects/x; fi",
    "(\n  cd ~/Projects\n  rm -rf x\n)", "(cd ~/Projects && rm -rf x) 2>/dev/null", "(rm -rf ~/Projects)",
    "bash -c 'cd ~/Projects && rm -rf x'", "cd ~/Projects && bash -c 'rm -rf x'", "cd ~/Projects && sudo sh -c 'rm -rf x'",
    "env -C ~/Projects rm -rf x", "env --chdir=$HOME/Projects rm -rf x", "env --chdir ~/Projects rm -rf x",
    "sudo -D ~/Projects rm -rf x", "eval 'cd ~/Projects' && rm -rf x", "eval rm -rf ~/Projects/x",
    'cd ~/Projects && rm -rf "$PWD"', 'cd ~/Projects && rm -rf "$(pwd)/x"', "cd ~/Documents && find -L ~/Projects -delete",
    "cd ~/Proj* && rm -rf x",
    # What comes after a `bash -c` is read too.
    "bash -c 'cd /tmp' && rm -rf ~/Projects/x", "bash -c 'ls'; rm -rf ~/Projects",
])
def test_a_delete_after_any_kind_of_cd_is_still_marked(house, command):
    assert _for_good(command)


@pytest.mark.parametrize("command", [
    'cd "$DIR" && rm -rf x', 'cd "$(mktemp -d)" && rm -rf x', "cd - && rm x", "popd; rm x", "pushd; rm x",
    "pushd +1; rm x", "pushd ~/Projects; pushd /tmp; popd; rm x", "cd ~nobody-here && rm x",
    'cd "$DIR" && find . -delete', 'env -C "$DIR" rm x',
])
def test_a_relative_delete_in_a_folder_that_cannot_be_followed_is_marked(house, command):
    assert _for_good(command)
    # A path that says where it is does not depend on the folder.
    assert not _for_good(command.replace("rm x", "rm ~/Downloads/x").replace("rm -rf x", "rm -rf ~/Downloads/x")
                         .replace("find .", "find ~/Downloads"))


@pytest.mark.parametrize("command", [
    "rm old.txt", "cd ~/Documents && rm old.txt", "cd ~/Documents && rm -rf *", "cd ~/Documents; (rm -r drafts)",
    "cd /tmp && rm -rf build", "pushd /tmp; popd; rm old.txt", "(cd ~/Projects && ls); rm old.txt",
    "(cd /tmp && ls) && rm -rf ~/Downloads/a", "bash -c 'cd ~/Projects'; rm old.txt",
    "env -C ~/Projects ls && rm old.txt", 'rm -rf "$HOME/Documents/a (1)"', '(rm "notes (final)")',
    "cd ~/Documents && find . \\( -name '*.tmp' \\) -delete", "echo $(date) && cd ~/Documents && rm old.txt",
    "if [ -d ~/Documents ]; then cd ~/Documents && rm -rf drafts; fi", "rm -rf $SOMEDIR/x",
])
def test_ordinary_deletes_that_undo_brings_back_are_not_marked(house, command):
    assert not _for_good(command)


@pytest.mark.parametrize("command", [
    "rm ~/code/old", "rm -rf ~/code/", "rm -rf ~/code/*", "cd ~/code && rm -rf old", "cd ~/code && rm -rf *",
    "cd ~/code && find . -delete", "find ~/code/ -delete", "find -H ~/code -delete", "rm -rf ~/out/stuff",
    "cd ~/out && rm -rf stuff", "rm -rf TMP/into/old", "cd TMP/into && rm -rf old", "rm -rf TMP/into/*",
])
def test_a_delete_through_a_link_to_where_undo_does_not_reach_is_marked(house, command):
    assert _for_good(command)


@pytest.mark.parametrize("command", [
    "rm ~/code", "rm ~/out", "find ~/code -delete",     # the link itself, not what it points at
    "rm ~/papers/drafts/a", "cd ~/papers && rm -rf drafts", "rm -rf ~/Documents/nothing/*",
])
def test_a_link_that_stays_where_undo_reaches_is_not_marked(house, command):
    assert not _for_good(command)


def test_without_restore_points_links_and_the_folder_still_decide_what_is_in_home(house):
    for command in ("rm old.txt", "rm -rf TMP/into/old", "(cd ~/Documents && rm a)", 'cd "$D" && rm a'):
        assert _for_good(command, covered=False), command
    for command in ("cd /tmp && rm -rf build", "rm -rf /tmp/x", "env -C /tmp rm x"):
        assert not _for_good(command, covered=False), command


def test_another_volume_inside_home_is_not_brought_back(house, monkeypatch):
    real = narrate.os.lstat

    def lstat(path, *args, **kwargs):
        st = real(path, *args, **kwargs)
        if str(path).startswith(str(house / "disk")):
            values = list(st)
            values[2] += 1      # st_dev
            return narrate.os.stat_result(values)
        return st

    monkeypatch.setattr(narrate.os, "lstat", lstat)
    for command in ("rm -rf ~/disk", "rm ~/disk/photo.jpg", "cd ~/disk && rm -rf *"):
        assert _for_good(command), command
    assert not _for_good("rm -rf ~/Downloads/a")


def test_a_folder_with_a_mount_or_a_volume_in_it_is_not_brought_back(house, tmp_path, monkeypatch):
    (house / "Documents" / "nas").mkdir(parents=True, exist_ok=True)
    (house / "Documents" / "plain").mkdir(exist_ok=True)
    table = tmp_path / "mountinfo"
    point = str(house / "Documents" / "nas").replace(" ", "\\040")
    table.write_text(f"40 28 0:35 / {point} rw,relatime - nfs4 server:/export rw\n")
    monkeypatch.setattr(narrate, "MOUNTINFO", str(table))
    for command in ("rm -rf ~/Documents", "rm -rf ~/Documents/*", "find ~/Documents -delete"):
        assert _for_good(command), command
    assert not _for_good("rm -rf ~/Documents/plain")
    table.write_text("")
    real = narrate.os.lstat

    def lstat(path, *args, **kwargs):
        st = real(path, *args, **kwargs)
        if str(path) == str(house / "Documents" / "nas"):
            values = list(st)
            values[2] += 1      # st_dev: a subvolume one step down
            return narrate.os.stat_result(values)
        return st

    monkeypatch.setattr(narrate.os, "lstat", lstat)
    assert _for_good("rm -rf ~/Documents") and not _for_good("rm -rf ~/Documents/plain")


def _risk_of_the_last(*commands, **event):
    n = narrate.Narrator()
    n.files_undone = True
    for command in commands:
        n.irreversible = False
        n.on_event({"kind": "tool", "name": "Bash", "input": {"command": command}, **event})
    return n.irreversible


@pytest.mark.parametrize("commands", [
    ("cd ~/Projects", "rm -rf x"),
    ("cd ~/Projects && ls", "ls", "rm old.txt"),
    ("cd Projects", "cd old", "rm -rf x"),
    ("pushd ~/Projects", "rm -rf x"),
    ('cd "$DIR"', "rm old.txt"),
    ("pushd ~/Projects", "popd", "rm old.txt"),
    ("cd ~/code", "rm -rf old"),
    ("cd /tmp", "rm -rf *"),            # outside home the shell may be back where it started
    ("cd /tmp", "rm -rf Projects"),
])
def test_a_cd_holds_for_the_turns_next_commands(house, commands):
    assert _risk_of_the_last(*commands)


@pytest.mark.parametrize("commands", [
    ("cd ~/Documents", "rm old.txt"),
    ("cd ~/Documents", "rm -rf *"),
    ("cd /tmp", "rm -rf build"),
    ('cd "$DIR"', "cd ~/Documents && rm old.txt"),
    ('cd "$DIR"', "rm ~/Downloads/a"),
    ("(cd ~/Projects && ls)", "rm old.txt"),
    ("bash -lc 'cd ~/Projects && ls'", "rm old.txt"),      # a shell of its own, as each of Codex's commands is
])
def test_a_cd_that_does_not_reach_the_next_command_leaves_it_alone(house, commands):
    assert not _risk_of_the_last(*commands)


def test_a_subagents_shell_and_the_next_turns_are_their_own(house):
    n = narrate.Narrator()
    n.files_undone = True
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "cd ~/Projects"}, "parent": "task-1"})
    n.on_event({"kind": "tool", "name": "Bash", "input": {"command": "rm old.txt"}})
    assert not n.irreversible
    assert not _risk_of_the_last("rm old.txt")


def test_many_maybe_cds_and_odd_paths_never_raise(house):
    assert _for_good("; ".join(f"if x; then cd d{i}; fi" for i in range(40)) + "; rm x")
    for command in ("rm -rf 'a\x00b'", "cd 'a\x00b' && rm x", "rm " + "a/" * 3000, "rm )", "( ( rm", "cd a b; rm x"):
        narrate.shell_step(command, covered=True)


@pytest.mark.parametrize("call", [
    {"kind": "tool", "name": "mcp__bombadil-os__rollback", "id": "r1", "input": {}},
    {"kind": "tool", "name": "Bash", "id": "r1", "input": {"command": "bombadil undo"}},
], ids=["the tool", "the command"])
def test_an_undo_counts_only_when_it_went_back(call):
    n = narrate.Narrator()
    n.on_event(call)
    n.on_event({"kind": "tool_result", "id": "r1", "output": "Say undo again to do it.", "error": True})
    assert n.done == [] and n.summary() == ""
    n.on_event({**call, "id": "r2"})
    n.on_event({"kind": "tool_result", "id": "r2", "output": "Undone.", "error": False})
    n.on_event({**call, "id": "r3"})      # a second one that fails leaves the first counted
    n.on_event({"kind": "tool_result", "id": "r3", "output": "Nothing to undo yet.", "error": True})
    assert n.done == ["Undid the last change"]
