"""Bombadil settings: /etc/bombadil/config.toml, overridden by ~/.config/bombadil/config.toml."""

import json
import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import paths

SYSTEM_CONFIG = Path("/etc/bombadil/config.toml")
PROVIDERS = ("claude", "codex")
# The model each provider's CLI is asked for. Claude gets Sonnet: one-word replies took 8 to 19 s on
# the CLI's own default (Opus with the 1M window), and Sonnet halves the price per token. Codex has
# none here and keeps its own default until [models] codex = "..." says otherwise.
DEFAULT_MODELS = {"claude": "sonnet"}
# What a person can pick for Claude's turns, strongest first (launcher.MODEL_WORDS, the AI card). The
# names are the CLI's own aliases, so each is the newest model of its kind the installed CLI knows.
CLAUDE_MODELS = ("fable", "opus", "sonnet", "haiku")
# How hard Claude thinks, as the CLI's --effort takes it; "default" passes no flag.
EFFORTS = ("low", "medium", "high", "xhigh", "max")
DEFAULT_EFFORT = "default"
EXPLAIN = ("brief", "normal", "teach")
TASKS_AT_ONCE = 3     # how many asks run beside each other (docs/design/several-tasks.md); 1 is one at a time
MOST_TASKS = 8
TABLES = ("models", "effort", "talk")   # tables the two config files are merged key by key in


@dataclass
class Config:
    provider: str = "claude"
    model: str | None = None          # the model for `provider`, as older config files wrote it
    models: dict[str, str] = field(default_factory=dict)   # [models] claude = "...", codex = "..."
    effort: dict[str, str] = field(default_factory=dict)   # [effort] claude = "high"
    snapshots: bool = True
    explain: str = "normal"     # brief | normal | teach: how much it shows without being asked
    tasks_at_once: int = TASKS_AT_ONCE
    talk_send: bool = True      # [talk] send: heard words go at once; false leaves them in the pill for Enter
    talk_model: str = ""        # [talk] model: a whisper.cpp model file of your own, for another language

    def model_for(self, provider: str) -> str | None:
        """What to pass the CLI as --model: the [models] entry, else a bare `model` for the
        configured provider, else the default, else nothing (the CLI's own default)."""
        return (self.models.get(provider) or (self.model if provider == self.provider else None)
                or DEFAULT_MODELS.get(provider))

    def effort_for(self, provider: str) -> str | None:
        """What to pass the CLI as --effort: the [effort] entry if it is a level, else nothing
        (the model's own default)."""
        value = self.effort.get(provider)
        return value if value in EFFORTS else None

    @property
    def configured(self) -> bool:
        return user_config_path().exists()


def user_config_path() -> Path:
    return paths.config_dir() / "config.toml"


def _tasks(value) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        return TASKS_AT_ONCE
    return min(max(value, 1), MOST_TASKS)


def load() -> Config:
    merged: dict = {}
    for path in (SYSTEM_CONFIG, user_config_path()):
        if path.exists():
            try:
                for key, value in tomllib.loads(path.read_text()).items():
                    if key in TABLES and isinstance(value, dict) and isinstance(merged.get(key), dict):
                        merged[key] = {**merged[key], **value}
                    else:
                        merged[key] = value
            except tomllib.TOMLDecodeError as e:
                # A typo must not keep the desktop's daemon from starting.
                print(f"bombadil: {path} is not valid TOML and is left out: {e}", file=sys.stderr)
    cfg = Config(
        provider=merged.get("provider", "claude"),
        model=merged.get("model"),
        models=_table(merged, "models"),
        effort=_table(merged, "effort"),
        snapshots=bool(merged.get("snapshots", True)),
        explain=merged.get("explain", "normal"),
        tasks_at_once=_tasks(merged.get("tasks_at_once")),
        talk_send=_talk(merged).get("send") is not False,
        talk_model=str(_talk(merged).get("model") or ""),
    )
    if cfg.explain not in EXPLAIN:
        cfg.explain = "normal"
    if cfg.provider not in PROVIDERS:
        raise ValueError(f"unknown provider {cfg.provider!r}, expected one of {PROVIDERS}")
    return cfg


def _talk(data: dict) -> dict:
    """The [talk] table, with only the two keys it has, of the right kinds."""
    table = data.get("talk")
    if not isinstance(table, dict):
        return {}
    kept = {}
    if isinstance(table.get("send"), bool):
        kept["send"] = table["send"]
    if isinstance(table.get("model"), str) and table["model"]:
        kept["model"] = table["model"]
    return kept


def _table(data: dict, name: str) -> dict[str, str]:
    table = data.get(name)
    if not isinstance(table, dict):
        return {}
    return {k: v for k, v in table.items() if isinstance(v, str) and v}


def save_choice(provider: str, *, model: str | None = None, effort: str | None = None) -> bool:
    """Keep a pick of model or effort in the person's config file, changing only its own lines, so
    that what they wrote by hand stays. False when nothing was written: there is no file yet (no AI is
    chosen, and writing one would answer the first-boot question), or it cannot be read or edited."""
    path = user_config_path()
    wanted = [(table, value) for table, value in (("models", model), ("effort", effort)) if value is not None]
    try:
        text = path.read_text()
        tomllib.loads(text)
        for table, value in wanted:
            text = _set_key(text, table, provider, value)
        data = tomllib.loads(text)
        if any(_table(data, table).get(provider) != value for table, value in wanted):
            return False
        target = path.resolve()   # a link to the person's own copy stays a link
        tmp = target.with_name(f".{target.name}.tmp")
        tmp.write_text(text)
        os.chmod(tmp, target.stat().st_mode & 0o777)
        os.replace(tmp, target)
    except (OSError, ValueError) as e:
        if path.exists():
            print(f"bombadil: could not save the choice to {path}: {e}", file=sys.stderr)
        return False
    return True


def _set_key(text: str, table: str, key: str, value: str) -> str:
    """`text` with `key = "value"` in [table], whether the line, or the table, is there yet."""
    lines = text.splitlines()
    head = next((i for i, line in enumerate(lines) if line.split("#")[0].strip() == f"[{table}]"), None)
    entry = f'{key} = "{value}"'
    if head is None:
        lines += ([""] if lines and lines[-1].strip() else []) + [f"[{table}]", entry]
        return "\n".join(lines) + "\n"
    end = next((i for i in range(head + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    for i in range(head + 1, end):
        found = re.match(rf"""(\s*{re.escape(key)}\s*=\s*)("[^"]*"|'[^']*')(.*)$""", lines[i])
        if found:
            lines[i] = f'{found[1]}"{value}"{found[3]}'
            return "\n".join(lines) + "\n"
    while end > head + 1 and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, entry)
    return "\n".join(lines) + "\n"


def save_user(provider: str, model: str | None = None) -> Path:
    path = user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        before = tomllib.loads(path.read_text())
    except (OSError, ValueError):
        before = {}
    kept = {name: _table(before, name) for name in ("models", "effort")}   # switching provider keeps these
    lines = [f'provider = "{provider}"']
    if model:
        lines.append(f'model = "{model}"')
    if before.get("explain") in EXPLAIN:   # a setting people made in words stays when the provider changes
        lines.append(f'explain = "{before["explain"]}"')
    if isinstance(before.get("tasks_at_once"), int):
        lines.append(f'tasks_at_once = {_tasks(before["tasks_at_once"])}')
    for key in ("snapshots", "recovery"):   # and the switches a person set by hand
        if isinstance(before.get(key), bool):
            lines.append(f"{key} = {str(before[key]).lower()}")
    for name, table in kept.items():
        if table:
            lines += ["", f"[{name}]"] + [f'{k} = "{v}"' for k, v in table.items()]
    if talk := _talk(before):   # and how talking was set
        lines += ["", "[talk]"] + [f"{k} = {json.dumps(v)}" for k, v in talk.items()]
    path.write_text("\n".join(lines) + "\n")
    return path
