import json
from pathlib import Path

import pytest

from freeze_guard.forecast import ForecastError, parse_hourly

FIXTURE = Path(__file__).parent / "fixtures" / "nws_hourly.json"


def test_parse_fixture():
    hours = parse_hourly(json.loads(FIXTURE.read_text()))
    assert len(hours) == 12
    first = hours[0]
    assert first.temp_f == 36
    assert first.precip_chance == 10
    assert first.start.utcoffset() is not None  # timezone-aware
    assert hours[3].summary == "Freezing Rain"


def test_null_precip_chance_becomes_zero():
    hours = parse_hourly(json.loads(FIXTURE.read_text()))
    assert hours[9].precip_chance == 0


def test_celsius_is_converted():
    data = {"properties": {"periods": [{
        "startTime": "2026-12-11T18:00:00-06:00", "endTime": "2026-12-11T19:00:00-06:00",
        "temperature": 0, "temperatureUnit": "C",
        "probabilityOfPrecipitation": {"value": 50}, "shortForecast": "Snow",
    }]}}
    assert parse_hourly(data)[0].temp_f == 32


@pytest.mark.parametrize("bad", [{}, {"properties": {}}, {"properties": {"periods": []}}])
def test_bad_payloads_raise(bad):
    with pytest.raises(ForecastError):
        parse_hourly(bad)
