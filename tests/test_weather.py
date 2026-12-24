import pytest
import requests

from database import db
from modules import weather

SAMPLE = {
    "current": {"temperature_2m": 30.1, "relative_humidity_2m": 55,
                "precipitation": 0.0, "wind_speed_10m": 12.0},
    "daily": {
        "time": ["2026-10-30", "2026-10-31", "2026-11-01"],
        "temperature_2m_max": [33, 32, 31],
        "temperature_2m_min": [21, 20, 20],
        "precipitation_sum": [0.0, 8.2, 0.0],
        "precipitation_probability_max": [10, 80, 5],
    },
}


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


class FakeResponse:
    def __init__(self, payload, fail=False):
        self.payload, self.fail = payload, fail

    def raise_for_status(self):
        if self.fail:
            raise requests.HTTPError("500")

    def json(self):
        return self.payload


def test_parse_forecast():
    out = weather.parse_forecast(SAMPLE)
    assert len(out["daily"]) == 3
    assert out["daily"][1] == {"date": "2026-10-31", "temp_max": 32, "temp_min": 20,
                               "rain_mm": 8.2, "rain_prob": 80}
    assert out["current"]["temperature"] == 30.1


def test_parse_bad_data():
    with pytest.raises(weather.WeatherError):
        weather.parse_forecast({"oops": 1})


def test_rain_advice_rain_expected():
    daily = weather.parse_forecast(SAMPLE)["daily"]
    adv = weather.rain_advice(daily)
    assert adv["level"] == "rain_expected"
    assert adv["days"] == ["2026-10-31"]


def test_rain_advice_no_rain():
    daily = [{"date": "d1", "rain_prob": 10, "rain_mm": 0.0},
             {"date": "d2", "rain_prob": 20, "rain_mm": 1.0}]
    assert weather.rain_advice(daily)["level"] == "no_rain_expected"


def test_rain_advice_unknown_when_no_values():
    daily = [{"date": "d1", "rain_prob": None, "rain_mm": None}]
    assert weather.rain_advice(daily)["level"] == "unknown"
    assert weather.rain_advice([])["level"] == "unknown"


def test_default_and_saved_location():
    assert weather.get_location()["place"] == "Sangli"
    weather.save_location("Miraj", 16.82, 74.64)
    loc = weather.get_location()
    assert loc == {"place": "Miraj", "latitude": 16.82, "longitude": 74.64}


def test_location_validation():
    with pytest.raises(ValueError):
        weather.save_location("", 10, 10)
    with pytest.raises(ValueError):
        weather.save_location("X", 95, 10)
    with pytest.raises(ValueError):
        weather.save_location("X", 10, 200)
    with pytest.raises(ValueError):
        weather.save_location("X", "abc", 10)


def test_fetch_forecast_ok(monkeypatch):
    monkeypatch.setattr(weather.requests, "get",
                        lambda *a, **k: FakeResponse(SAMPLE))
    assert len(weather.fetch_forecast(16.85, 74.58)["daily"]) == 3


def test_fetch_forecast_network_error(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("no internet")
    monkeypatch.setattr(weather.requests, "get", boom)
    with pytest.raises(weather.WeatherError):
        weather.fetch_forecast(16.85, 74.58)


def test_search_places(monkeypatch):
    payload = {"results": [{"name": "Sangli", "admin1": "Maharashtra",
                            "country": "India", "latitude": 16.85, "longitude": 74.58}]}
    monkeypatch.setattr(weather.requests, "get",
                        lambda *a, **k: FakeResponse(payload))
    res = weather.search_places("Sangli")
    assert res[0]["admin1"] == "Maharashtra"
    with pytest.raises(ValueError):
        weather.search_places("a")


def test_search_places_no_results(monkeypatch):
    monkeypatch.setattr(weather.requests, "get",
                        lambda *a, **k: FakeResponse({}))
    assert weather.search_places("zzzzqq") == []