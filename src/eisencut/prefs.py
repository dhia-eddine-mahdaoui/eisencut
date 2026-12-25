"""What the person chose in Settings, kept in one small file for all projects."""
from __future__ import annotations
import json, os
from pathlib import Path

HOME = Path(os.environ.get("EISENCUT_HOME") or Path.home() / ".eisencut")
DEFAULTS = dict(updates="auto", folder="", power="balanced")
CHOICES = dict(updates=("auto", "tell", "off"), power=("quiet", "balanced", "full"))          # power: how much of the computer background work may take


def load() -> dict:
    try: got = json.loads((HOME / "settings.json").read_text("utf8"))
    except (OSError, ValueError): got = {}
    out = {k: got.get(k, v) if isinstance(got, dict) else v for k, v in DEFAULTS.items()}
    return {k: v if isinstance(v, str) and (k not in CHOICES or v in CHOICES[k]) else DEFAULTS[k] for k, v in out.items()}


def save(new: dict) -> dict:
    for k, v in new.items():
        if k not in DEFAULTS: raise ValueError(f"unknown setting '{k}'. There are: {', '.join(DEFAULTS)}")
        if k in CHOICES and v not in CHOICES[k]: raise ValueError(f"{k} must be one of {', '.join(CHOICES[k])}")
        if not isinstance(v, str): raise ValueError(f"{k} must be text")
    d = {**load(), **new}; HOME.mkdir(parents=True, exist_ok=True); t = HOME / "settings.part"; t.write_text(json.dumps(d, indent=1), "utf8"); t.replace(HOME / "settings.json"); return d
