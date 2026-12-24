"""Weather forecast from Open-Meteo (free, no API key, needs internet).

The numbers are a FORECAST, not a measurement from your field.
"""
from contextlib import closing
from datetime import datetime, timezone

import requests

from database.db import get_connection

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

DEFAULT_LOCATION = {"place": "Sangli", "latitude": 16.8524, "longitude": 74.5815}

# Placeholder limits for the rain notice. Change them to suit your farm.
RAIN_PROB_LIMIT = 60     # percent
RAIN_MM_LIMIT = 5.0      # millimetres per day
LOOKAHEAD_DAYS = 2       # today + tomorrow

SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_settings (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    place      TEXT NOT NULL,
    latitude   REAL NOT NULL,
    longitude  REAL NOT NULL
);
"""


class WeatherError(Exception):
    """Raised when the weather service cannot be reached or gives bad data."""


# ---------------- saved location ----------------
def _connect():
    conn = get_connection()
    conn.executescript(SCHEMA)
    return conn


def get_location():
    with closing(_connect()) as conn:
        row = conn.execute("SELECT place, latitude, longitude FROM weather_settings "
                           "WHERE id = 1").fetchone()
    return dict(row) if row else dict(DEFAULT_LOCATION)


def save_location(place, latitude, longitude):
    place = (place or "").strip()
    if not place:
        raise ValueError("Place name cannot be empty.")
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError):
        raise ValueError("Latitude and longitude must be numbers.")
    if not -90 <= lat <= 90:
        raise ValueError("Latitude must be between -90 and 90.")
    if not -180 <= lon <= 180:
        raise ValueError("Longitude must be between -180 and 180.")
    with closing(_connect()) as conn:
        with conn:
            conn.execute(
                """INSERT INTO weather_settings (id, place, latitude, longitude)
                   VALUES (1, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       place = excluded.place,
                       latitude = excluded.latitude,
                       longitude = excluded.longitude""",
                (place, lat, lon),
            )


# ---------------- Open-Meteo calls ----------------
def search_places(name, count=5, timeout=10):
    """Find places by name. Returns a list of dicts (may be empty)."""
    name = (name or "").strip()
    if len(name) < 2:
        raise ValueError("Type at least 2 letters of the place name.")
    try:
        r = requests.get(GEOCODE_URL, params={"name": name, "count": count,
                                              "language": "en", "format": "json"},
                         timeout=timeout)
        r.raise_for_status()
        results = r.json().get("results") or []
    except (requests.RequestException, ValueError) as e:
        raise WeatherError(f"Could not search places: {e}")
    return [{
        "name": x.get("name", ""),
        "admin1": x.get("admin1", ""),
        "country": x.get("country", ""),
        "latitude": x["latitude"],
        "longitude": x["longitude"],
    } for x in results if "latitude" in x and "longitude" in x]


def parse_forecast(data):
    """Turn the Open-Meteo JSON into simple dicts. Missing values become None."""
    try:
        daily = data["daily"]
        days = []
        for i, day in enumerate(daily["time"]):
            days.append({
                "date": day,
                "temp_max": daily["temperature_2m_max"][i],
                "temp_min": daily["temperature_2m_min"][i],
                "rain_mm": daily["precipitation_sum"][i],
                "rain_prob": daily["precipitation_probability_max"][i],
            })
    except (KeyError, IndexError, TypeError):
        raise WeatherError("Weather service returned unexpected data.")

    cur = data.get("current") or {}
    return {
        "current": {
            "temperature": cur.get("temperature_2m"),
            "humidity": cur.get("relative_humidity_2m"),
            "rain_mm": cur.get("precipitation"),
            "wind_kmh": cur.get("wind_speed_10m"),
        },
        "daily": days,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def fetch_forecast(latitude, longitude, timeout=10):
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m",
        "daily": ("temperature_2m_max,temperature_2m_min,precipitation_sum,"
                  "precipitation_probability_max"),
        "timezone": "auto",
        "forecast_days": 7,
    }
    try:
        r = requests.get(FORECAST_URL, params=params, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise WeatherError(f"Could not get the forecast: {e}")
    return parse_forecast(data)


# ---------------- rain notice ----------------
def rain_advice(daily, lookahead=LOOKAHEAD_DAYS,
                prob_limit=RAIN_PROB_LIMIT, mm_limit=RAIN_MM_LIMIT):
    """Simple rule on the next days. Returns {'level', 'message', 'days'}.

    level: 'rain_expected', 'no_rain_expected' or 'unknown'.
    """
    wet_days, known = [], 0
    for d in daily[:lookahead]:
        prob, mm = d.get("rain_prob"), d.get("rain_mm")
        if prob is None and mm is None:
            continue
        known += 1
        if (prob is not None and prob >= prob_limit) or (mm is not None and mm >= mm_limit):
            wet_days.append(d["date"])

    if known == 0:
        return {"level": "unknown",
                "message": "Rain forecast not available.", "days": []}
    if wet_days:
        return {"level": "rain_expected",
                "message": ("Rain is forecast on " + ", ".join(wet_days) +
                            ". Check your field before irrigating. "
                            "This is a forecast, not a guarantee."),
                "days": wet_days}
    return {"level": "no_rain_expected",
            "message": "No significant rain forecast for the next "
                       f"{lookahead} day(s). Forecasts can be wrong.",
            "days": []}