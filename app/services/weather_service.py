"""Weather integration service with caching, env-var API keys, and graceful fallbacks.

Supports:
  - OpenWeatherMap (requires OPENWEATHER_API_KEY)
  - WeatherAPI.com (requires WEATHERAPI_KEY)
  - Open-Meteo (free, no key required; referenced in Soil Whisperer IEEE Paper)

API keys are read strictly on the server from environment variables and are
never exposed to frontend JavaScript. When live weather is unavailable, the
service returns available=False with an honest error message instead of
inventing fake live weather readings.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import requests
from flask import current_app

from app.extensions import db
from app.models import WeatherHistory

logger = logging.getLogger(__name__)

# Simple in-memory TTL cache: {normalized_location: (expiry_epoch, payload)}
_WEATHER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

# WMO Weather interpretation codes for Open-Meteo
_WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("Clear Sky", "fa-sun"),
    1: ("Mainly Clear", "fa-sun"),
    2: ("Partly Cloudy", "fa-cloud-sun"),
    3: ("Overcast", "fa-cloud"),
    45: ("Fog", "fa-smog"),
    48: ("Depositing Rime Fog", "fa-smog"),
    51: ("Light Drizzle", "fa-cloud-rain"),
    53: ("Moderate Drizzle", "fa-cloud-rain"),
    55: ("Dense Drizzle", "fa-cloud-rain"),
    61: ("Slight Rain", "fa-cloud-rain"),
    63: ("Moderate Rain", "fa-cloud-showers-heavy"),
    65: ("Heavy Rain", "fa-cloud-showers-heavy"),
    71: ("Slight Snow", "fa-snowflake"),
    73: ("Moderate Snow", "fa-snowflake"),
    75: ("Heavy Snow", "fa-snowflake"),
    80: ("Slight Rain Showers", "fa-cloud-sun-rain"),
    81: ("Moderate Rain Showers", "fa-cloud-showers-heavy"),
    82: ("Violent Rain Showers", "fa-cloud-showers-heavy"),
    95: ("Thunderstorm", "fa-cloud-bolt"),
    96: ("Thunderstorm with Hail", "fa-cloud-bolt"),
    99: ("Severe Thunderstorm with Hail", "fa-cloud-bolt"),
}


def clear_weather_cache() -> None:
    _WEATHER_CACHE.clear()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _fetch_openweather(location: str, api_key: str, timeout: int) -> dict[str, Any]:
    cur_resp = requests.get(
        "https://api.openweathermap.org/data/2.5/weather",
        params={"q": location, "appid": api_key, "units": "metric"},
        timeout=timeout,
    )
    cur_resp.raise_for_status()
    cur = cur_resp.json()

    fc_resp = requests.get(
        "https://api.openweathermap.org/data/2.5/forecast",
        params={"q": location, "appid": api_key, "units": "metric"},
        timeout=timeout,
    )
    fc_resp.raise_for_status()
    fc_json = fc_resp.json()

    daily: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in fc_json.get("list", []):
        dt_txt = item.get("dt_txt", "")
        if dt_txt:
            day_key = dt_txt.split(" ")[0]
            daily[day_key].append(item)

    forecast = []
    for day_key in sorted(daily.keys())[:5]:
        entries = daily[day_key]
        temps = [e["main"]["temp"] for e in entries if "main" in e]
        rain_sum = sum(float(e.get("rain", {}).get("3h", 0.0)) for e in entries)
        hum_avg = sum(float(e["main"]["humidity"]) for e in entries if "main" in e) / max(len(entries), 1)
        mid = entries[len(entries) // 2]
        cond = mid["weather"][0]["description"].title() if mid.get("weather") else "Mixed"
        forecast.append({
            "date": day_key,
            "temp_min": round(min(temps), 1) if temps else None,
            "temp_max": round(max(temps), 1) if temps else None,
            "humidity": round(hum_avg, 0),
            "rainfall": round(rain_sum, 1),
            "condition": cond,
            "icon": "fa-cloud-sun",
        })

    rain_1h = float(cur.get("rain", {}).get("1h", cur.get("rain", {}).get("3h", 0.0)))
    wind_ms = float(cur.get("wind", {}).get("speed", 0.0))
    return {
        "available": True,
        "location": f"{cur.get('name', location)}",
        "temperature": round(float(cur["main"]["temp"]), 1),
        "humidity": round(float(cur["main"]["humidity"]), 1),
        "rainfall": round(rain_1h, 1),
        "wind_speed": round(wind_ms * 3.6, 1),  # m/s -> km/h
        "condition": cur["weather"][0]["description"].title() if cur.get("weather") else "Clear",
        "icon": "fa-cloud-sun",
        "forecast": forecast,
        "source": "OpenWeatherMap",
        "fetched_at": _now_iso(),
        "cached": False,
        "error": "",
    }


def _fetch_weatherapi(location: str, api_key: str, timeout: int) -> dict[str, Any]:
    resp = requests.get(
        "https://api.weatherapi.com/v1/forecast.json",
        params={"key": api_key, "q": location, "days": 5, "aqi": "no", "alerts": "no"},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    cur = data["current"]
    loc = data["location"]

    forecast = []
    for day in data.get("forecast", {}).get("forecastday", [])[:5]:
        d = day["day"]
        forecast.append({
            "date": day["date"],
            "temp_min": round(float(d["mintemp_c"]), 1),
            "temp_max": round(float(d["maxtemp_c"]), 1),
            "humidity": round(float(d["avghumidity"]), 0),
            "rainfall": round(float(d.get("totalprecip_mm", 0.0)), 1),
            "condition": d["condition"]["text"],
            "icon": "fa-cloud-sun",
        })

    return {
        "available": True,
        "location": f"{loc.get('name', location)}, {loc.get('region', '')}".strip(", "),
        "temperature": round(float(cur["temp_c"]), 1),
        "humidity": round(float(cur["humidity"]), 1),
        "rainfall": round(float(cur.get("precip_mm", 0.0)), 1),
        "wind_speed": round(float(cur.get("wind_kph", 0.0)), 1),
        "condition": cur["condition"]["text"],
        "icon": "fa-cloud-sun",
        "forecast": forecast,
        "source": "WeatherAPI.com",
        "fetched_at": _now_iso(),
        "cached": False,
        "error": "",
    }


def _fetch_open_meteo(location: str, timeout: int) -> dict[str, Any]:
    query = location.split(",")[0].strip()
    geo_resp = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": query, "count": 1, "language": "en", "format": "json"},
        timeout=timeout,
    )
    geo_resp.raise_for_status()
    geo_data = geo_resp.json()
    results = geo_data.get("results")
    if not results:
        raise ValueError(f"Could not resolve coordinates for location '{location}'.")

    place = results[0]
    lat = place["latitude"]
    lon = place["longitude"]
    resolved_name = ", ".join(p for p in [place.get("name"), place.get("admin1"), place.get("country")] if p)

    wx_resp = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,relative_humidity_2m_mean",
            "forecast_days": 5,
            "timezone": "auto",
        },
        timeout=timeout,
    )
    wx_resp.raise_for_status()
    wx = wx_resp.json()
    cur = wx["current"]
    daily = wx.get("daily", {})

    cond_text, icon = _WMO_CODES.get(int(cur.get("weather_code", 0)), ("Clear", "fa-sun"))
    forecast = []
    dates = daily.get("time", [])
    for i, d_str in enumerate(dates[:5]):
        w_code = int(daily.get("weather_code", [0] * len(dates))[i])
        f_cond, f_icon = _WMO_CODES.get(w_code, ("Partly Cloudy", "fa-cloud-sun"))
        forecast.append({
            "date": d_str,
            "temp_min": round(float(daily["temperature_2m_min"][i]), 1),
            "temp_max": round(float(daily["temperature_2m_max"][i]), 1),
            "humidity": round(float(daily.get("relative_humidity_2m_mean", [0] * len(dates))[i]), 0),
            "rainfall": round(float(daily.get("precipitation_sum", [0] * len(dates))[i]), 1),
            "condition": f_cond,
            "icon": f_icon,
        })

    return {
        "available": True,
        "location": resolved_name,
        "latitude": lat,
        "longitude": lon,
        "temperature": round(float(cur["temperature_2m"]), 1),
        "humidity": round(float(cur["relative_humidity_2m"]), 1),
        "rainfall": round(float(cur.get("precipitation", 0.0)), 1),
        "wind_speed": round(float(cur.get("wind_speed_10m", 0.0)), 1),
        "condition": cond_text,
        "icon": icon,
        "forecast": forecast,
        "source": "Open-Meteo",
        "fetched_at": _now_iso(),
        "cached": False,
        "error": "",
    }


def _record_weather_history(user_id: int, weather: dict[str, Any]) -> None:
    try:
        entry = WeatherHistory(
            user_id=user_id,
            location=weather["location"][:160],
            temperature=float(weather["temperature"]),
            humidity=float(weather["humidity"]),
            rainfall=float(weather["rainfall"]),
            wind_speed=float(weather["wind_speed"]),
            condition=str(weather["condition"])[:120],
            source=str(weather["source"])[:60],
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as exc:  # pragma: no cover - defensive DB guard
        db.session.rollback()
        logger.warning("Failed to record WeatherHistory: %s", exc)


def get_weather_for_location(location: str | None, user_id: int | None = None, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch current weather and 5-day forecast with TTL caching and error handling."""
    clean_loc = (location or "").strip()
    if not clean_loc:
        return {
            "available": False,
            "location": "",
            "error": "No farming location is set in your profile yet. Update your location in My Profile to view live weather.",
            "source": "Unconfigured",
            "fetched_at": _now_iso(),
            "forecast": [],
            "cached": False,
        }

    ttl = int(current_app.config.get("WEATHER_CACHE_TTL_SECONDS", 900))
    timeout = int(current_app.config.get("WEATHER_HTTP_TIMEOUT", 6))
    cache_key = clean_loc.lower()

    if not force_refresh and cache_key in _WEATHER_CACHE:
        expiry, cached_payload = _WEATHER_CACHE[cache_key]
        if time.time() < expiry:
            payload = dict(cached_payload)
            payload["cached"] = True
            return payload

    provider = current_app.config.get("WEATHER_PROVIDER", "open-meteo")
    owm_key = current_app.config.get("OPENWEATHER_API_KEY", "")
    wapi_key = current_app.config.get("WEATHERAPI_KEY", "")
    allow_open_meteo = bool(current_app.config.get("ENABLE_OPEN_METEO_FALLBACK", True))

    errors: list[str] = []
    result: dict[str, Any] | None = None

    try:
        if provider == "openweathermap" and owm_key:
            result = _fetch_openweather(clean_loc, owm_key, timeout)
        elif provider == "weatherapi" and wapi_key:
            result = _fetch_weatherapi(clean_loc, wapi_key, timeout)
        elif owm_key and provider == "auto":
            result = _fetch_openweather(clean_loc, owm_key, timeout)
        elif wapi_key and provider == "auto":
            result = _fetch_weatherapi(clean_loc, wapi_key, timeout)
    except (requests.RequestException, KeyError, ValueError) as exc:
        logger.warning("Primary weather provider '%s' failed for '%s': %s", provider, clean_loc, exc)
        errors.append(f"{provider}: {exc}")

    if result is None and (provider == "open-meteo" or allow_open_meteo):
        try:
            result = _fetch_open_meteo(clean_loc, timeout)
        except (requests.RequestException, KeyError, ValueError) as exc:
            logger.warning("Open-Meteo weather fetch failed for '%s': %s", clean_loc, exc)
            errors.append(f"open-meteo: {exc}")

    if result is not None:
        _WEATHER_CACHE[cache_key] = (time.time() + ttl, result)
        if user_id is not None:
            _record_weather_history(user_id, result)
        return result

    detail = "; ".join(errors) if errors else "No weather provider API key configured and Open-Meteo fallback is disabled."
    return {
        "available": False,
        "location": clean_loc,
        "error": f"Live weather service is currently unavailable ({detail}). Please enter environmental values manually when using predictions.",
        "source": "Unavailable",
        "fetched_at": _now_iso(),
        "forecast": [],
        "cached": False,
    }


def get_weather_provider_status() -> dict[str, Any]:
    """Return safe, non-secret status of configured weather providers."""
    return {
        "active_provider": current_app.config.get("WEATHER_PROVIDER", "open-meteo"),
        "openweathermap_configured": bool(current_app.config.get("OPENWEATHER_API_KEY")),
        "weatherapi_configured": bool(current_app.config.get("WEATHERAPI_KEY")),
        "open_meteo_enabled": bool(current_app.config.get("ENABLE_OPEN_METEO_FALLBACK", True))
        or current_app.config.get("WEATHER_PROVIDER") == "open-meteo",
        "cache_ttl_seconds": int(current_app.config.get("WEATHER_CACHE_TTL_SECONDS", 900)),
    }
