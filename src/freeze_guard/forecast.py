"""Hourly forecast from the US National Weather Service (api.weather.gov).

Free, no API key. Two calls:
  1. /points/{lat},{lon}  -> tells us which forecast grid our house is in
  2. that grid's forecastHourly URL -> one entry per hour for the next ~7 days
"""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime

API = "https://api.weather.gov"


class ForecastError(Exception):
    """The forecast couldn't be fetched or understood."""


@dataclass(frozen=True)
class Hour:
    start: datetime  # timezone-aware
    end: datetime
    temp_f: float
    precip_chance: int  # 0-100 (%)
    summary: str  # e.g. "Chance Light Snow"


def fetch_hourly(latitude: float, longitude: float, user_agent: str) -> list[Hour]:
    points = _get_json(f"{API}/points/{latitude:.4f},{longitude:.4f}", user_agent)
    try:
        hourly_url = points["properties"]["forecastHourly"]
    except (KeyError, TypeError) as e:
        raise ForecastError(f"NWS /points response had no forecastHourly URL: {e}") from e
    return parse_hourly(_get_json(hourly_url, user_agent))


def parse_hourly(data: dict) -> list[Hour]:
    """Turn the NWS forecastHourly JSON into a list of Hour."""
    try:
        periods = data["properties"]["periods"]
    except (KeyError, TypeError) as e:
        raise ForecastError(f"Unexpected NWS hourly format: {e}") from e

    hours = []
    for p in periods:
        temp = float(p["temperature"])
        if p.get("temperatureUnit", "F") == "C":
            temp = temp * 9 / 5 + 32
        # NWS sends null instead of 0 sometimes.
        chance = (p.get("probabilityOfPrecipitation") or {}).get("value") or 0
        hours.append(
            Hour(
                start=datetime.fromisoformat(p["startTime"]),
                end=datetime.fromisoformat(p["endTime"]),
                temp_f=temp,
                precip_chance=int(chance),
                summary=p.get("shortForecast", ""),
            )
        )
    if not hours:
        raise ForecastError("NWS returned an empty hourly forecast.")
    return hours


def _get_json(url: str, user_agent: str, attempts: int = 3) -> dict:
    """GET a URL and parse JSON. NWS has occasional hiccups, so retry a couple of times."""
    req = urllib.request.Request(
        url, headers={"User-Agent": user_agent, "Accept": "application/geo+json"}
    )
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.load(resp)
        except Exception as e:  # network errors, HTTP 5xx, bad JSON
            last_error = e
            if attempt < attempts - 1:
                time.sleep(5)
    raise ForecastError(f"Couldn't fetch {url}: {last_error}")
