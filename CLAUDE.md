# CLAUDE.md

Context for Claude Code working in this repo.

## What this is

A cron-driven Python script that turns two TP-Link Kasa outdoor plugs (powering de-icing / heat
cables) on ~30 min before forecast freezing precipitation and off 8 h after it ends. It runs on a
spare always-on computer at the owner's house. The owner is a mechanical engineer, comfortable with
technical work but not a software developer. **Readability beats cleverness**: plain functions,
comments that explain *why*, no frameworks.

Background: an earlier attempt driven by Alexa routines failed because Alexa can't reason about
forecasts or "N hours after". IFTTT is being discontinued for Kasa. Home Assistant was considered and
may come later (Pyscript + Tailscale for phone access), but v1 is deliberately just a script.

## How it works

- `logic.py` holds the whole decision. One persisted timestamp, `on_until`. Each run: if any
  forecast hour overlapping `[now, now + lead_minutes]` is stormy (`temp <= max_temp_f` and
  `precip_chance >= min_precip_chance`), set `on_until = max(on_until, hour.end + tail_hours)`.
  Plugs are on while `now < on_until`. `on_until` never moves backwards.
- `desired_state()` returns `True` / `False` / `None`; `None` means "forecast failed and we're not
  in an on-window, so don't touch the plugs". Never turn plugs **off** on a forecast failure.
- `mode` in config (`auto` | `on` | `off`) is the manual override.
- Forecast: NWS `api.weather.gov` (`/points` → `forecastHourly`). US only, no key, requires a
  User-Agent. Stdlib `urllib` only; no `requests`.
- Plugs: `python-kasa` (async). Newer firmware needs TP-Link cloud credentials even for local
  control (KLAP). For 2-outlet plugs we switch each child outlet individually.
- All datetimes are timezone-aware. Logs show local time.

## Layout

```
src/freeze_guard/
  cli.py        entry point (`freeze-guard` console script / `python -m freeze_guard`)
  logic.py      pure decision functions  <- most changes land here
  forecast.py   NWS fetch + parse -> list[Hour]
  plugs.py      python-kasa control, returns PlugResult per plug (never raises)
  config.py     config.toml -> Config dataclass (env KASA_USERNAME/KASA_PASSWORD override)
  state.py      state.json (atomic write)
tests/          pytest; fixtures/nws_hourly.json is a sample NWS response
config.example.toml   documented template; real config.toml is gitignored (holds password)
```

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
# Offline dry run against the fixture, pretending it's a given time:
.venv/bin/freeze-guard --config config.toml --dry-run \
  --forecast-file tests/fixtures/nws_hourly.json --now 2026-12-11T19:35:00-06:00
```

`--forecast-file` and `--now` are hidden testing flags.

## Conventions

- Dependencies: `python-kasa` only. Ask before adding more.
- Python >= 3.11 (uses `tomllib`).
- Keep `logic.py` free of I/O, and add a test for any behavior change there.
- Exit code 1 if the forecast failed or any plug failed (so cron/monitoring can notice); 2 on config errors.
- Never commit `config.toml`, `state.json`, or logs.
- User-facing docs (README) are written for the owner: concrete commands, no jargon without explanation.

## Ideas / not done yet

- Refreeze case (rain above freezing, then a hard freeze).
- Notifications (ntfy.sh or email) on turn-on and on repeated forecast failures.
- A "stale forecast" alarm if `last_forecast_ok` is hours old.
- Possible migration to Home Assistant + Pyscript for phone control/override.
