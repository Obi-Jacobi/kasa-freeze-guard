"""The small JSON file that remembers things between cron runs."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class State:
    on_until: datetime | None = None  # plugs stay on until this time
    last_run: datetime | None = None
    last_forecast_ok: datetime | None = None  # last time the forecast fetch worked
    last_plugs_on: bool | None = None  # what we last told the plugs


def load(path: Path) -> State:
    if not path.exists():
        return State()
    raw = json.loads(path.read_text())
    return State(
        on_until=_dt(raw.get("on_until")),
        last_run=_dt(raw.get("last_run")),
        last_forecast_ok=_dt(raw.get("last_forecast_ok")),
        last_plugs_on=raw.get("last_plugs_on"),
    )


def save(path: Path, state: State) -> None:
    data = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in asdict(state).items()}
    # Write to a temp file then rename, so a crash never leaves half a file.
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, path)


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None
