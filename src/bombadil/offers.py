"""The buttons Bombadil offers under a turn's closing line: what a button may say.

The model writes them (the os-mcp `offer_actions` tool), and it may have read a hostile page or mail first, so the
words are checked before anybody sees them. A press is the person's go-ahead and not their typing: it queues the
button's words as their next ask, but nothing that asks for their own words (an address, a draft's text, the desk, a
routine) accepts them (agentd._press_ask). So what is shown has to be all that is sent, and a button may not hold what
a typed line is trusted for: a web or e-mail address, a "!" command, a word the pill answers itself, words that read
as a send or a payment, which are the person's own press on the real button, or an ask that only typed words can do.
"""

import re
import unicodedata

from . import launcher, plaintext
from .browserd.tools import Talk
from .desk import asked_for_desk

MOST = 3
LONGEST = 70                     # a button is one short line on the pill
# Endings of files that no web address has, so that "node.js" or "config.toml" is not taken for a site.
FILE_ENDINGS = frozenset(("cfg", "conf", "desktop", "ini", "js", "json", "log", "qml", "service", "timer", "toml",
                          "ts", "txt", "yaml", "yml"))
# Words that would make a button look like the person's own press, wherever they stand: what they say reaches
# somebody else or spends money.
RELEASES = frozenset(("buy", "merge", "pay", "publish", "purchase", "push", "resend", "send", "submit", "tweet"))
# The same for words that also name things ("the boot order", "set up mail"): refused only where they are the verb,
# which is first, after a lead-in ("yes, ...", "go ahead and ..."), or after "and" or "then".
VERBS = frozenset(("accept", "approve", "comment", "confirm", "decline", "email", "forward", "mail", "order", "post",
                   "reply", "share", "sign", "transfer", "upload"))
LEAD_INS = frozenset(("ahead", "also", "and", "finally", "go", "just", "now", "ok", "okay", "please", "so", "sure",
                      "then", "yes"))
# What only the person's own typed words can ask for, besides the desk: a routine, another model.
TYPED_ONLY = re.compile(r"\bevery (?:other )?(?:\d+ )?(?:minute|hour|day|night|morning|evening|week|weekday|month)s?\b"
                        r"|\b(?:hourly|nightly|daily|weekly|monthly)\b"
                        r"|\b(?:another|better|bigger|faster|other|stronger) model\b", re.IGNORECASE)


class Refused(Exception):
    """A button that may not be shown. The message is for the model."""


def _plain(text: str) -> str:
    """One line with nothing in it that draws as nothing, reorders or hides its letters. NFKC first, so that a full
    width or a ligature letter is checked as the letters it shows."""
    text = plaintext.strip(unicodedata.normalize("NFKC", text))
    kept = "".join(c for c in text if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(kept.split())


def _releases(text: str) -> bool:
    if launcher.is_send_word(text):
        return True
    words = re.findall(r"[^\W\d_]+", text.casefold().replace("e-mail", "email"))
    if RELEASES.intersection(words):
        return True
    first = next((i for i, w in enumerate(words) if w not in LEAD_INS), len(words))
    for i, word in enumerate(words):
        if word not in VERBS or not (i == first or (i and words[i - 1] in ("and", "then"))):
            continue
        if word == "sign" and words[i + 1:i + 2] in (["in"], ["out"]):
            continue                    # (signing in is theirs to do on the page, and the button only opens it)
        return True
    return False


def _check(text: str, taken) -> None:
    if not text:
        raise Refused("A button needs words.")
    if len(text) > LONGEST:
        raise Refused(f"A button is one line of at most {LONGEST} characters: say it shorter.")
    if text[0] in "![":
        raise Refused("A button is the user's next ask in plain words, not a command: it cannot begin with ! or [.")
    heard = Talk()
    heard.typed(text)
    sites = [host for host, port in heard.hosts if port or host.rsplit(".", 1)[-1] not in FILE_ENDINGS]
    if sites or "@" in text or "://" in text:
        raise Refused("A button cannot hold a web or e-mail address: say what to do in words.")
    if _releases(text):
        raise Refused("Sending and paying are the user's own press on the real button, never a button of yours.")
    if asked_for_desk(text) or TYPED_ONLY.search(text):
        raise Refused("A press is not typing, so a button cannot make a routine or change the desk or the model: "
                      "offer something a press can do, or say what the user can type.")
    if taken(text):
        # (Typed, the words would be answered by the pill itself; a press goes to you, so the two would differ.)
        raise Refused(f"\"{text}\" is a word the pill answers itself: write the ask out in a few more words.")


def _pill_word(text: str) -> bool:
    return launcher.match(text) is not None


def clean(actions, taken=_pill_word) -> list[str]:
    """The buttons as they are shown, from what the model gave: one to three short asks. Raises Refused. `taken` says
    whether the pill answers these words itself (launcher.match with what agentd knows)."""
    if not isinstance(actions, list) or not actions:
        raise Refused("actions is a list of one to three short asks.")
    if len(actions) > MOST:
        raise Refused(f"At most {MOST} buttons: keep the ones most likely to be wanted.")
    out: list[str] = []
    for one in actions:
        if not isinstance(one, str):
            raise Refused("Each action is text: the words of one button.")
        text = _plain(one)
        _check(text, taken)
        if text.casefold() not in (t.casefold() for t in out):
            out.append(text)
    return out
