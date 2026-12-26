"""The models and efforts a person can pick for Claude's turns, and how Bombadil names them.

The ids are in config (CLAUDE_MODELS, EFFORTS). Here are the words the AI card, the pill and the lines show for
them, and the reading of a full model id such as "claude-sonnet-5-6" back into "Sonnet 5.6".
"""

import re

from . import config

TITLES = {"fable": "Fable", "opus": "Opus", "sonnet": "Sonnet", "haiku": "Haiku"}
HINTS = {
    "fable": "The strongest, for the hardest work. Uses your limit fastest.",
    "opus": "For coding and harder work. Uses your limit faster.",
    "sonnet": "The everyday one.",
    "haiku": "The fastest, for simple things.",
}
EFFORT_TITLES = {"default": "Default", "low": "Low", "medium": "Medium", "high": "High", "xhigh": "X-high",
                 "max": "Max"}
EFFORT_HINTS = {
    "default": "Claude decides how hard to think.",
    "low": "Quick answers, little thinking.",
    "medium": "Thinks a moderate amount.",
    "high": "Thinks longer before it acts.",
    "xhigh": "Longer still, for difficult work.",
    "max": "As long as it needs. Slow, and uses your limit fast.",
}

# "claude-sonnet-5-6", a dated "claude-haiku-4-5-20251001", a window variant "claude-opus-5-5[1m]".
_ID = re.compile(r"claude-(fable|opus|sonnet|haiku|mythos)-(\d{1,2})(?:-(\d{1,2}))?(?:-\d{8})?(?:\[1m\])?"
                 r"(?:-v\d+(?::\d+)?)?$")


def family(model: str | None) -> str:
    """"opus" for the alias "opus" and for any full Opus id; "" for a model that is none of the four."""
    if model in TITLES:
        return model
    found = _ID.search(model or "")
    return found[1] if found and found[1] in TITLES else ""


def pretty(model: str | None) -> str:
    """"Sonnet 5.6" for a full id, "Sonnet" for the alias, and anything else as it is."""
    if model in TITLES:
        return TITLES[model]
    found = _ID.search(model or "")
    if not found:
        return model or ""
    version = found[2] + (f".{found[3]}" if found[3] else "")
    return f"{found[1].capitalize()} {version}"


def picked_model(model: str) -> str:
    """What the line says when a model was chosen."""
    back = ' Say "use sonnet" to go back.' if model != "sonnet" else ""
    return f"Using {TITLES[model]} from the next message.{back}"


def picked_effort(effort: str) -> str:
    """What the line says when an effort was chosen."""
    back = ' Say "effort default" to go back.' if effort != config.DEFAULT_EFFORT else ""
    return f"{EFFORT_TITLES[effort]} effort from the next message.{back}"


def effort_word(effort: str | None) -> str:
    """"x-high" for "xhigh", as a sentence or the pill says it."""
    return EFFORT_TITLES.get(effort or config.DEFAULT_EFFORT, str(effort)).lower()


def options() -> tuple[list[dict], list[dict]]:
    """The models and the efforts, in the order the AI card shows them."""
    models = [{"id": m, "title": TITLES[m], "hint": HINTS[m]} for m in config.CLAUDE_MODELS]
    efforts = [{"id": e, "title": EFFORT_TITLES[e], "hint": EFFORT_HINTS[e]}
               for e in (config.DEFAULT_EFFORT, *config.EFFORTS)]
    return models, efforts
