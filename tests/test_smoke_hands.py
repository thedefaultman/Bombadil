"""The browser hands' part of the VM smoke test, run here: the script's own lines, word for word, against the real
browser service and a real headless Chromium.

What stands in is the machine round them: Hyprland answers with one browser window and a mouse kept in this test,
a press of "move the mouse" also moves it in the page the way a person's does (browserd_fakes/hands_stage.py), and
the panel is on the screen while the test says so. The image, the real compositor and the real panel are what
scripts/test-vm.sh is for: nothing here says that they work. Skips when there is no Chromium. """

import json
import os
import re
import subprocess
import threading
import time

import pytest
from browserd_fakes import chromium
from browserd_fakes.hands_stage import Stage
from payload import ROOT
from test_vm_harness import SMOKE, smoke_function

from bombadil.browserd import client as browserd
from bombadil.browserd import leaving

FUNCTIONS = ("check", "wait_for", "hypr_do", "drawer_away", "hands_page", "hands_do", "hands_spots", "mouse_at",
             "mouse_to", "mouse_is_at", "hands_mouse_takes_over")
CHECKS = ["hands-open-a-page", "hands-panel-shown", "hands-click-a-button", "hands-leave-the-mouse-alone",
          "hands-stop-at-send", "hands-mouse-takes-over", "hands-stay-off", "hands-end", "hands-browser-hide",
          "hands-browser-away"]
REST = (500, 40)        # where the mouse is before anybody moves it: over the window, as it can be on a machine
CLIENTS = [{"class": "bombadil-browser", "workspace": {"name": "special:browser"}, "at": [0, 0], "size": [1000, 800]}]


def the_block() -> str:
    """The lines of the smoke test that are about the hands, as they are run."""
    text = SMOKE.read_text()
    start = text.index("  hands_page\n")
    end = "  check hands-browser-away wait_for 30 drawer_away browser\n"
    return text[start:text.index(end) + len(end)]


class Compositor:
    """Hyprland as the script sees it. `hyprctl` writes what it is asked for into a folder and waits for the answer,
    which is given here."""

    def __init__(self, folder, stage_of, moves: bool = True):
        self.folder, self.stage_of, self.moves = folder, stage_of, moves
        self.mouse, self.went = REST, []
        self._over = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._over.is_set():
            for ask in sorted(self.folder.glob("ask.*")):
                words, answer = ask.read_text().strip(), "ok"
                if words == "-j clients":
                    answer = json.dumps(CLIENTS)
                elif words == "-j cursorpos":
                    answer = json.dumps(dict(zip("xy", self.mouse)))
                else:
                    x, y = re.fullmatch(r"dispatch hl\.dsp\.cursor\.move\(\{ x = (\d+), y = (\d+) \}\)", words).groups()
                    self.go(int(x), int(y))
                ask.unlink()
                done = self.folder / ask.name.replace("ask", "tmp")
                done.write_text(answer)
                done.rename(self.folder / ask.name.replace("ask", "answer"))
            time.sleep(0.02)

    def go(self, x: int, y: int) -> None:
        self.went.append((x, y))
        if self.moves:
            self.mouse = (x, y)
            stage = self.stage_of()
            if stage.service.hands.hand is not None:
                stage.person().move(x, y)

    def close(self) -> None:
        self._over.set()
        self._thread.join(5)


STAND_INS = r"""
ok=0; fail=0
say() { echo "BOMBADIL-SMOKE: $*"; }
diag() { :; }
shot() { say "SHOT $1"; }
as_user() { "$@"; }
hyprctl() { local n t=$SECONDS; n="$BASHPID.$RANDOM"      # (a name no earlier answer has: each call is a subshell)
  printf '%s\n' "$*" >"$DESK/new.$n"; mv "$DESK/new.$n" "$DESK/ask.$n"
  for _ in $(seq 400); do [[ -e "$DESK/answer.$n" ]] && { cat "$DESK/answer.$n"; return 0; }; sleep 0.02; done
  echo "stand-in hyprctl $*: no answer after $((SECONDS - t))s" >&2; return 1; }
hypr_json() { hyprctl -j "$1"; }
special_shown() { [[ -e "$DESK/shown" ]]; }
mcp_call() { [[ "$1 $2" == 'hide_panel {"name":"browser"}' ]] && rm -f "$DESK/shown"; }
"""


@pytest.fixture(scope="module")
def proc():
    chrome = chromium.Chromium()
    try:
        chrome.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    yield chrome
    chrome.stop()


@pytest.fixture
def smoke(home, proc):
    """`smoke(lines, moves)`: runs lines of the smoke script here, and gives what it said and the mouse's moves."""
    closing = []

    def run(lines: str, moves: bool = True):
        desk = home / "desk"
        desk.mkdir()
        (desk / "shown").touch()
        box = {}
        desktop = Compositor(desk, lambda: box["stage"], moves)
        closing.append(desktop)
        stage = box["stage"] = Stage(proc, lambda path, query: (404, ""), cursor=lambda: desktop.mouse,
                                     guard=leaving.load())
        closing.append(stage)
        body = "".join(smoke_function(name) for name in FUNCTIONS) + lines
        for old, new in {"/usr/share/bombadil/src": str(ROOT / "src"), "/tmp/smoke": f"{home}/smoke"}.items():
            assert old in body, old
            body = body.replace(old, new)
        told = re.search(r"^hands=[a-f0-9]+", SMOKE.read_text(), re.MULTILINE).group()
        script = "\n".join(["set -u", told, f"hands_port={chromium.free_port()}", STAND_INS, body,
                            'echo "ok=$ok fail=$fail"'])
        done = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=120,
                              check=False, env={**os.environ, "DESK": str(desk)})
        return done.stdout, done.stderr, desktop, stage
    yield run
    for thing in closing:
        thing.close()


def test_the_smoke_tests_lines_for_the_hands_pass_against_the_real_service_and_a_real_page(smoke):
    out, err, desktop, stage = smoke(the_block())
    assert re.findall(r"PASS ([\w-]+)", out) == CHECKS, out + err
    assert out.endswith("ok=10 fail=0\n") and err == ""
    # The picture is taken while the pointer waits on Send, before anybody reaches for the mouse.
    assert out.index("PASS hands-stop-at-send") < out.index("SHOT hands") < out.index("PASS hands-mouse-takes-over")
    # The mouse went over the window and then back where it was, and nothing of the hands is left behind.
    assert len(desktop.went) >= 2 and desktop.went[-1] == REST
    assert all(100 < x < 900 and 100 < y < 700 for x, y in desktop.went[:-1])
    with pytest.raises(browserd.BrowserdError) as e:
        stage.ask("hands_look", hand="50fe50fe50fe50fe")
    assert e.value.code == "no_hand"


def test_the_checks_that_matter_most_can_fail(smoke, home):
    # Hyprland says "ok" and moves no mouse, and the button that sends is called Next, which the guard lets pass: the
    # page's "it went out" and the browser that is still the machine's are what the two checks are there to see.
    page = "  hands_page\n"
    lines = the_block().replace(page, page + "  sed -i 's/>Send</>Next</' /tmp/smoke-hands/index.html\n")
    script = smoke_function("hands_do").replace('press("Send")', 'press("Next")')
    out, err, desktop, _ = smoke(script + lines, moves=False)
    failed = re.findall(r"FAIL ([\w-]+)", out)
    assert failed == ["hands-stop-at-send", "hands-mouse-takes-over", "hands-stay-off"], out + err
    assert "it went out" in next(line for line in out.splitlines() if "FAIL hands-stop-at-send" in line)
    took = (home / "smoke.hands-mouse-takes-over.log").read_text()      # all of it: the FAIL line keeps the end only
    assert len(desktop.went) == 5, out + err + took       # each of the four places, and back


def test_every_check_of_the_hands_is_in_the_script_once_and_only_where_there_is_a_browser_to_spare():
    text = SMOKE.read_text()
    assert re.findall(r"^ *check (hands-[\w-]+) ", text, re.MULTILINE) == CHECKS
    block = text.index("  hands_page\n")
    # In the block that skips the round trips over a reboot, and before what is measured at rest: a frame or a
    # listener left on the page would show there.
    assert text.rindex('if [[ -z "$round_trip" ]]; then', 0, block) > text.index("check browserd-unit-answers")
    assert block < text.index("check idle-cpu")
