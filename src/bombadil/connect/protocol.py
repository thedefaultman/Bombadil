"""What every part of connections agrees on: error codes, refs, and how somebody else's words are made plain.

Other people write the messages, names and titles that pass through here (a Slack message, a ticket's title, a
notification's text, an invitation), so nothing in this module trusts its input. The service runs every Message, Task
and Event a driver hands over through `clean_message`, `clean_task` and `clean_event`, so what reaches agentd, the
model and the bar has no control, invisible or direction-changing characters, is cut to a known size, and has only the
keys of the shapes in `driver.py`. A ref is checked before a key is taken out of it.
"""

import json
import math
import re
import sys
from datetime import date
from urllib.parse import urlsplit

from .. import calls, plaintext
from .driver import EVENT_KEYS, KINDS, MESSAGE_KEYS, STATES, TASK_KEYS  # (re-exported for callers)

# What a request that failed says in `code`, next to the sentence in `error`.
NO_CONNECTION = "no_connection"
NOT_FOUND = "not_found"
BAD_REQUEST = "bad_request"
REFUSED = "refused"
AGENT = "agent"                 # a press from inside an agent's turn
BLOCKED = "blocked"
AUTH = "auth"
RATE_LIMITED = "rate_limited"
SERVICE_DOWN = "service_down"
ALREADY = "already"             # that press was performed
BUSY = "busy"
CHANGED = "changed"             # the fingerprint is not what was pressed for
UNKNOWN_OUTCOME = "unknown_outcome"
INTERNAL = "internal"
CODES = (NO_CONNECTION, NOT_FOUND, BAD_REQUEST, REFUSED, AGENT, BLOCKED, AUTH, RATE_LIMITED, SERVICE_DOWN, ALREADY,
         BUSY, CHANGED, UNKNOWN_OUTCOME, INTERNAL)

SERVICES = ("slack", "linear", "notion", "jira", "todoist", "clickup")
CALENDAR = "calendar"        # a connection of its own kind (docs/CALENDAR.md): nothing in it is a message or a task
CONVERSATION_KINDS = ("dm", "group", "channel", "private")
SOURCES = ("slack", "notification")
PROVIDERS = ("google", "outlook", "canvas", "moodle", "icloud", "other")     # whose calendar it is, by its link
ANSWERS = ("yes", "no", "maybe", "waiting", "")

MAX_LINE = 1 << 20           # a request or a push is at most this long
MAX_TEXT = 4000              # a message's text
MAX_TITLE = 200
MAX_NAME = 120
MAX_REASON = 80
MAX_FIELDS = 6
MAX_REF = 200
MAX_URL = 2000
MAX_PEOPLE = 10              # guests an event names; how many there are is a number beside them
MAX_GUESTS = 100_000
MAX_ALARM = 1440             # minutes: a reminder more than a day ahead is not one for the meeting
MAX_TIME = 1e11              # a time past the year 5000 is a mistake or a joke, and is not one every calendar can show

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f  \ud800-\udfff]")   # not \t or \n
_CONTROL_LINE = re.compile(r"[\x00-\x1f\x7f-\x9f  \ud800-\udfff]")
_REF = re.compile(r"[a-z]{2,12}:[A-Za-z0-9_.:@/+=-]{1,%d}" % (MAX_REF - 13))
_ID = re.compile(r"[A-Za-z0-9_.:@/+=-]{1,80}")
_CONNECTION_ID = re.compile(r"(slack|mcp|calendar):[A-Za-z0-9_.-]{1,60}")
_PROPOSAL_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
_EVENT_REF = re.compile(r"(calendar:[A-Za-z0-9_.-]{1,60})/[0-9a-f]{16}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def log(text) -> None:
    print(f"bombadil-connect: {' '.join(str(text).split())}"[:400], file=sys.stderr, flush=True)


class Refusal(Exception):
    """A request that cannot be done, said as a sentence for the person and a code for the program."""

    def __init__(self, code: str, sentence: str):
        super().__init__(sentence)
        self.code = code


# -- plain words --

def one_line(value, limit: int = MAX_NAME) -> str:
    """Somebody else's words as one plain line: no control, invisible or direction-changing characters and no
    lone surrogates (which cannot be stored or written), white space collapsed, at most `limit` characters."""
    return " ".join(plaintext.strip(_CONTROL_LINE.sub(" ", str(value if value is not None else ""))).split())[:limit]


def plain_text(value, limit: int = MAX_TEXT) -> str:
    """A message body: line breaks kept (one blank line at most), everything else as `one_line`, at most `limit`
    characters. Text that was cut ends with an ellipsis."""
    text = plaintext.strip(_CONTROL.sub(" ", str(value if value is not None else "")).replace("\r\n", "\n")
                           .replace("\r", "\n"))
    lines = [" ".join(line.split()) for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    text = "\n".join(out).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def web_url(value) -> str | None:
    """An address to open in the person's browser: http or https with a host, no spaces, or None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > MAX_URL or re.search(r"\s", value) or _CONTROL_LINE.search(value):
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    return value if parts.scheme in ("http", "https") and parts.hostname else None


# -- ids and refs --

def valid_ref(value) -> bool:
    return isinstance(value, str) and len(value) <= MAX_REF and _REF.fullmatch(value) is not None


def valid_connection_id(value) -> bool:
    return isinstance(value, str) and _CONNECTION_ID.fullmatch(value) is not None


def valid_proposal_id(value) -> bool:
    return isinstance(value, str) and _PROPOSAL_ID.fullmatch(value) is not None


def event_connection(ref) -> str | None:
    """`calendar:c1/<16 hex>` -> "calendar:c1", the connection an event's ref belongs to. None when it is not one."""
    match = _EVENT_REF.fullmatch(ref) if isinstance(ref, str) else None
    return match[1] if match else None


def slack_ref(team: str, channel: str, ts: str) -> str:
    """`slack:<team>/<channel>/<ts>`: a Slack message is named by its workspace, its conversation and its time."""
    return f"slack:{team}/{channel}/{ts}"


def split_slack_ref(ref) -> tuple[str, str, str]:
    """`slack:T1/C2/1727780000.000100` -> ("T1", "C2", "1727780000.000100"). Raises Refusal when it is not one."""
    if isinstance(ref, str) and ref.startswith("slack:") and valid_ref(ref):
        parts = ref[len("slack:"):].split("/")
        if len(parts) == 3 and all(parts):
            return parts[0], parts[1], parts[2]
    raise Refusal(NOT_FOUND, "That is not a message I know.")


def conversation_key(ref: str) -> str:
    """The conversation a message ref belongs to, which is what 'seen' is kept per: `slack:T1/C2`. Other refs are
    their own conversation."""
    if isinstance(ref, str) and ref.startswith("slack:"):
        parts = ref.split("/")
        if len(parts) == 3:
            return "/".join(parts[:2])
    return str(ref)


# -- shapes --

def finite(value, default: float = 0.0) -> float:
    """A number as a float, or `default` for what is not one (the ones JSON cannot hold among them)."""
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):   # (a number in JSON may have a thousand digits)
        return default
    return n if math.isfinite(n) else default


def _person(value) -> dict:
    value = value if isinstance(value, dict) else {}
    ident = str(value.get("id") or "")
    return {"id": ident if _ID.fullmatch(ident) else "", "name": one_line(value.get("name"), MAX_NAME)}


def clean_message(raw, connection: str) -> dict | None:
    """The Message a driver gave, as the service passes it on: only the keys of `MESSAGE_KEYS`, every text cut and
    plain, `connection` the service's own id for the driver's connection. None when it has no usable ref or
    no words at all (a message that is only a file, a join or a pin is not for the person)."""
    if not isinstance(raw, dict) or not valid_ref(raw.get("ref")):
        return None
    text = plain_text(raw.get("text"))
    if not text:
        return None
    conv = raw.get("conversation") if isinstance(raw.get("conversation"), dict) else {}
    kind = conv.get("kind") if conv.get("kind") in CONVERSATION_KINDS else "channel"
    thread = raw.get("thread")
    source = raw.get("source") if raw.get("source") in SOURCES else "slack"
    return {
        "ref": raw["ref"],
        "source": source,
        "connection": connection,
        "conversation": {"id": _person(conv)["id"], "name": one_line(conv.get("name"), MAX_NAME), "kind": kind},
        "thread": thread if valid_ref(thread) else None,
        "from": _person(raw.get("from")),
        "text": text,
        "ts": finite(raw.get("ts")),
        "mentions_me": bool(raw.get("mentions_me")),
        "mine": bool(raw.get("mine")),
        "reason": one_line(raw.get("reason"), MAX_REASON),
        "unread": bool(raw.get("unread")),
        "web_url": web_url(raw.get("web_url")),
    }


def clean_task(raw, connection: str) -> dict | None:
    """The Task a driver gave, as the service passes it on (see `clean_message`). None when it has no ref or
    no title."""
    if not isinstance(raw, dict) or not valid_ref(raw.get("ref")):
        return None
    title = one_line(raw.get("title"), MAX_TITLE)
    if not title:
        return None
    service = raw.get("service") if raw.get("service") in SERVICES else ""
    if not service:
        return None
    fields = []
    for f in (raw.get("fields") if isinstance(raw.get("fields"), list) else [])[:MAX_FIELDS]:
        if isinstance(f, dict) and one_line(f.get("label"), 40) and one_line(f.get("value"), MAX_NAME):
            fields.append({"key": one_line(f.get("key") or f.get("label"), 40),
                           "label": one_line(f.get("label"), 40), "value": one_line(f.get("value"), MAX_NAME)})
    due = one_line(raw.get("due"), 40)
    return {
        "ref": raw["ref"],
        "service": service,
        "connection": connection,
        "title": title,
        "why": one_line(raw.get("why"), MAX_REASON),
        "status": one_line(raw.get("status"), 60),
        "due": due or None,
        "url": web_url(raw.get("url")),
        "fields": fields,
    }


def _day(value) -> str | None:
    try:
        return value if isinstance(value, str) and _DAY.fullmatch(value) and date.fromisoformat(value) else None
    except ValueError:
        return None


def _place(value) -> str:
    """Where an event is, without the address of its call: that is the event's `call`, and Join opens it."""
    text = one_line(value, MAX_URL)
    while (found := calls.find_call(text)) is not None:
        text = text.replace(found["url"], " ")
    return one_line(text, MAX_TITLE)


def clean_event(raw, connection: str, calendar: str = "") -> dict | None:
    """The Event a calendar's driver gave, as the service keeps it and passes it on (see `clean_message`): only the
    keys of `EVENT_KEYS`, `connection` and `calendar` the service's own. None when its ref is not one of this
    connection's, when it has no time, or when it is a whole day that names none."""
    if not isinstance(raw, dict) or event_connection(raw.get("ref")) != connection:
        return None
    start, end = finite(raw.get("start"), -1.0), finite(raw.get("end"), -1.0)
    all_day = bool(raw.get("all_day"))
    first, last = (_day(raw.get("first_day")), _day(raw.get("last_day"))) if all_day else (None, None)
    if not 0 <= start <= MAX_TIME or (all_day and first is None):
        return None
    names = (one_line(p, MAX_NAME) for p in (raw.get("people") if isinstance(raw.get("people"), list) else [])[:100])
    people = [name for name in names if name][:MAX_PEOPLE]
    alarm = finite(raw.get("alarm"), -1.0)
    call = raw.get("call") if isinstance(raw.get("call"), dict) else {}
    return {
        "ref": raw["ref"],
        "connection": connection,
        "calendar": one_line(calendar, MAX_NAME),
        "title": one_line(raw.get("title"), MAX_TITLE) or "Busy",
        "start": start,
        "end": min(MAX_TIME, max(start, end)),
        "all_day": all_day,
        "first_day": first,
        "last_day": max(first, last or first) if all_day else None,
        "due": bool(raw.get("due")),
        "place": _place(raw.get("place")),
        "people": people,
        "guests": int(min(MAX_GUESTS, max(len(people), finite(raw.get("guests"))))),
        "answer": raw.get("answer") if raw.get("answer") in ANSWERS else "",
        "free": bool(raw.get("free")),
        "call": calls.call_of(call.get("url")),
        "url": web_url(raw.get("url")),
        "alarm": int(alarm) if 0 <= alarm <= MAX_ALARM else None,
        "notes": plain_text(raw.get("notes")),
    }


# -- framing --

def encode(obj: dict) -> bytes:
    """One line for a socket. Text goes as it is, not as \\u escapes, so a long message in a language that is not
    English is not six times as long; a lone surrogate cannot be written as text, so that line is escaped."""
    try:
        return (json.dumps(obj, allow_nan=False, ensure_ascii=False) + "\n").encode()
    except UnicodeEncodeError:
        return (json.dumps(obj, allow_nan=False) + "\n").encode()


def answer_ok(rid, result) -> dict:
    return {"id": rid, "ok": True, "result": result}


def answer_error(rid, sentence: str, code: str = INTERNAL) -> dict:
    return {"id": rid, "ok": False, "error": one_line(sentence, 300) or "That did not work.", "code": code}


__all__ = ["EVENT_KEYS", "KINDS", "MESSAGE_KEYS", "STATES", "TASK_KEYS"]
