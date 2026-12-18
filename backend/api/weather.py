"""OpenWeatherMap forecast, ported from server/utils/weather.js. Key comes from WEATHER_KEY."""
import os
from datetime import datetime
from typing import Optional

import httpx


def decide_seating(weather: Optional[dict]) -> dict:
    if not weather:
        return {"seating": "indoor", "reason": "Weather data unavailable"}
    temp, cond, pop = weather["temp"], weather["condition"].lower(), weather.get("precipitation", 0)
    if pop > 0.3 or any(w in cond for w in ("rain", "drizzle", "thunderstorm")):
        return {"seating": "indoor", "reason": f"Rainy weather ({weather['condition']})"}
    if temp < 10:
        return {"seating": "indoor", "reason": f"Too cold ({temp}°C)"}
    if temp > 35:
        return {"seating": "indoor", "reason": f"Too hot ({temp}°C)"}
    return {"seating": "outdoor", "reason": f"Pleasant weather ({temp}°C, {weather['condition']})"}


class WeatherClient:
    def forecast(self, date_s: str, lat, lon) -> Optional[dict]:
        key = os.environ.get("WEATHER_KEY")
        if not key or lat is None or lon is None:
            return None
        try:
            r = httpx.get("https://api.openweathermap.org/data/2.5/forecast",
                          params={"lat": lat, "lon": lon, "units": "metric", "appid": key}, timeout=5)
            r.raise_for_status()
            items = r.json()["list"]
            target = datetime.fromisoformat(date_s).replace(hour=12)
            same_day = [i for i in items if datetime.fromtimestamp(i["dt"]).date() == target.date()]
            best = min(same_day or items[:1], key=lambda i: abs(datetime.fromtimestamp(i["dt"]) - target))
            return {"temp": best["main"]["temp"], "condition": best["weather"][0]["main"],
                    "description": best["weather"][0]["description"], "precipitation": best.get("pop", 0),
                    "windSpeed": best["wind"]["speed"]}
        except Exception:
            return None  # the key is in the URL params: never log the exception text
