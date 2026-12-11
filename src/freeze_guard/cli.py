"""Command-line entry point. Cron runs this every ~10 minutes.

    freeze-guard --config config.toml             # normal run
    freeze-guard --config config.toml --dry-run   # show what it would do, touch nothing
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

from freeze_guard import config as config_mod
from freeze_guard import forecast, logic, plugs, state as state_mod

log = logging.getLogger("freeze_guard")


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    try:
        cfg = config_mod.load(args.config)
    except config_mod.ConfigError as e:
        print(f"Config problem: {e}", file=sys.stderr)
        return 2

    _setup_logging(cfg.log_path, verbose=args.dry_run or args.verbose or sys.stdout.isatty())
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    st = state_mod.load(cfg.state_path)

    # 1. Get the forecast and update the on-window.
    hours: list[forecast.Hour] = []
    forecast_ok = False
    try:
        if args.forecast_file:
            hours = forecast.parse_hourly(json.loads(Path(args.forecast_file).read_text()))
        else:
            hours = forecast.fetch_hourly(cfg.latitude, cfg.longitude, cfg.user_agent)
        forecast_ok = True
        st.last_forecast_ok = now
        st.on_until = logic.update_on_until(st.on_until, hours, now, cfg.rules)
    except forecast.ForecastError as e:
        log.error("Forecast unavailable: %s", e)

    if args.dry_run:
        _print_upcoming(hours, now, cfg.rules)

    # 2. Decide.
    want = logic.desired_state(cfg.mode, st.on_until, now, forecast_ok)
    on_until_txt = _local(st.on_until) if st.on_until else "-"
    decision = {True: "ON", False: "OFF", None: "LEAVE AS-IS"}[want]
    log.info(
        "mode=%s forecast=%s on_until=%s -> %s",
        cfg.mode, "ok" if forecast_ok else "FAILED", on_until_txt, decision,
    )

    # 3. Act.
    exit_code = 0
    if want is not None and not args.dry_run:
        results = plugs.set_plugs(cfg.plugs, want, cfg.kasa_username, cfg.kasa_password)
        for r in results:
            if r.ok:
                log.info("  %-12s %s%s", r.plug.name, decision, "" if r.changed else " (already)")
            else:
                log.error("  %-12s FAILED to set %s: %s", r.plug.name, decision, r.error)
                exit_code = 1
        if all(r.ok for r in results):
            st.last_plugs_on = want
    elif args.dry_run:
        log.info("Dry run: plugs not touched, state not saved.")

    if not args.dry_run:
        st.last_run = now
        state_mod.save(cfg.state_path, st)

    if not forecast_ok:
        exit_code = 1
    return exit_code


def _parse_args(argv):
    p = argparse.ArgumentParser(prog="freeze-guard", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default="config.toml", help="path to config.toml (default: ./config.toml)")
    p.add_argument("--dry-run", action="store_true", help="show the forecast and decision; don't touch plugs or state")
    p.add_argument("-v", "--verbose", action="store_true", help="also log to the screen")
    # Testing helpers
    p.add_argument("--forecast-file", help=argparse.SUPPRESS)  # use saved NWS JSON instead of the network
    p.add_argument("--now", help=argparse.SUPPRESS)  # pretend it's this ISO time
    return p.parse_args(argv)


def _setup_logging(log_path: Path, verbose: bool) -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)-5s %(message)s", "%Y-%m-%d %H:%M")
    file_handler = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3)
    file_handler.setFormatter(fmt)
    log.addHandler(file_handler)
    if verbose:
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        log.addHandler(console)
    log.setLevel(logging.INFO)


def _print_upcoming(hours, now, rules, count: int = 12) -> None:
    if not hours:
        return
    in_window = set(id(h) for h in logic.hours_in_window(hours, now, rules))
    print(f"\nNext {count} forecast hours (stormy = <= {rules.max_temp_f:g}°F and >= {rules.min_precip_chance}% precip):")
    print(f"  {'hour':<16} {'temp':>5} {'precip':>6}  {'':8} summary")
    for h in [h for h in hours if h.end > now][:count]:
        flags = ("STORMY " if logic.is_stormy(h, rules) else "") + ("<-" if id(h) in in_window else "")
        print(f"  {_local(h.start):<16} {h.temp_f:>4.0f}F {h.precip_chance:>5}%  {flags:<8} {h.summary}")
    print()


def _local(dt: datetime) -> str:
    return dt.astimezone().strftime("%a %m/%d %H:%M")


if __name__ == "__main__":
    raise SystemExit(main())
