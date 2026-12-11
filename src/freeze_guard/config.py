"""Load and check config.toml."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

VALID_MODES = ("auto", "on", "off")


class ConfigError(Exception):
    """Something in config.toml is missing or wrong."""


@dataclass(frozen=True)
class Rules:
    max_temp_f: float = 33
    min_precip_chance: int = 40
    lead_minutes: int = 30
    tail_hours: float = 8


@dataclass(frozen=True)
class Plug:
    name: str
    host: str
    outlets: tuple[int, ...] = ()  # empty = every outlet on the plug


@dataclass(frozen=True)
class Config:
    latitude: float
    longitude: float
    user_agent: str
    rules: Rules
    mode: str
    plugs: tuple[Plug, ...]
    kasa_username: str
    kasa_password: str
    state_path: Path
    log_path: Path
    source: Path = field(compare=False)


def load(path: str | Path) -> Config:
    path = Path(path).expanduser().resolve()
    if not path.exists():
        raise ConfigError(f"Config file not found: {path} (copy config.example.toml to config.toml)")

    with path.open("rb") as f:
        raw = tomllib.load(f)

    here = path.parent
    location = _section(raw, "location")
    rules_raw = raw.get("rules", {})
    control = raw.get("control", {})
    kasa = raw.get("kasa", {})
    files = raw.get("files", {})

    plugs = tuple(
        Plug(
            name=str(p.get("name", p.get("host", "plug"))),
            host=_required(p, "host", "[[plugs]]"),
            outlets=tuple(int(i) for i in p.get("outlets", ())),
        )
        for p in raw.get("plugs", [])
    )
    if not plugs:
        raise ConfigError("No [[plugs]] configured.")

    mode = str(control.get("mode", "auto")).lower()
    if mode not in VALID_MODES:
        raise ConfigError(f'[control] mode must be one of {VALID_MODES}, got "{mode}"')

    rules = Rules(
        max_temp_f=float(rules_raw.get("max_temp_f", Rules.max_temp_f)),
        min_precip_chance=int(rules_raw.get("min_precip_chance", Rules.min_precip_chance)),
        lead_minutes=int(rules_raw.get("lead_minutes", Rules.lead_minutes)),
        tail_hours=float(rules_raw.get("tail_hours", Rules.tail_hours)),
    )

    return Config(
        latitude=float(_required(location, "latitude", "[location]")),
        longitude=float(_required(location, "longitude", "[location]")),
        user_agent=str(location.get("user_agent", "freeze-guard")),
        rules=rules,
        mode=mode,
        plugs=plugs,
        # Environment variables win, so the password can stay out of the file.
        kasa_username=os.environ.get("KASA_USERNAME") or str(kasa.get("username", "")),
        kasa_password=os.environ.get("KASA_PASSWORD") or str(kasa.get("password", "")),
        state_path=here / files.get("state", "state.json"),
        log_path=here / files.get("log", "freeze-guard.log"),
        source=path,
    )


def _section(raw: dict, name: str) -> dict:
    if name not in raw:
        raise ConfigError(f"Missing [{name}] section.")
    return raw[name]


def _required(d: dict, key: str, where: str):
    if key not in d or d[key] in ("", None):
        raise ConfigError(f"Missing `{key}` in {where}.")
    return d[key]
