import time

import requests
import pandas as pd

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Edit these thresholds to taste
RAIN_PROB = 50     # % chance
RAIN_MM = 0.2      # mm per hour
UV_HIGH = 6        # UV index (6+ = high)
CLOUD_HIGH = 70    # % cloud cover
WIND_HIGH = 30     # km/h (sustained)

PERIODS = {"day": 1, "week": 7, "month": 16}  # 16 days is the API maximum

HOURLY_VARS = ["temperature_2m", "precipitation_probability", "precipitation",
               "uv_index", "cloud_cover", "wind_speed_10m", "wind_gusts_10m"]
DAILY_VARS = ["temperature_2m_max", "temperature_2m_min"]
CURRENT_VARS = ["temperature_2m", "apparent_temperature"]


def pick_place(name):
    r = requests.get(GEO_URL, params={"name": name, "count": 5}, timeout=10)
    r.raise_for_status()
    results = r.json().get("results")
    if not results:
        raise SystemExit(f"No place found for '{name}'")
    if len(results) > 1:
        for i, p in enumerate(results, 1):
            print(f"{i}. {p['name']}, {p.get('admin1', '')}, {p['country']}")
        choice = int(input("Pick one (number): ") or 1)
        return results[choice - 1]
    return results[0]


def _get_json(url, params, timeout, attempts=3):
    """GET with a couple of retries for transient Open-Meteo 5xx/429 errors."""
    for attempt in range(attempts):
        r = requests.get(url, params=params, timeout=timeout)
        if r.status_code < 500 and r.status_code != 429:
            r.raise_for_status()
            return r.json()
        if attempt == attempts - 1:
            r.raise_for_status()
        time.sleep(1.5 * (attempt + 1))


def geocode(name):
    """Resolve a place name to its best match, without prompting."""
    data = _get_json(GEO_URL, {"name": name, "count": 1}, timeout=10)
    results = data.get("results")
    if not results:
        raise ValueError(f"No place found for '{name}'")
    return results[0]


def get_forecast(place, days):
    params = {
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "hourly": ",".join(HOURLY_VARS),
        "daily": ",".join(DAILY_VARS),
        "current": ",".join(CURRENT_VARS),
        "timezone": "auto",
        "forecast_days": days,
    }
    data = _get_json(FORECAST_URL, params, timeout=15)

    df = pd.DataFrame(data["hourly"])
    df["time"] = pd.to_datetime(df["time"])
    df = df.set_index("time")

    # Open-Meteo stops returning precipitation_probability a few hours before
    # the end of the 16-day window, which comes back as null. Carry the last
    # known value forward so no check ever compares against NaN.
    df["precipitation_probability"] = (
        df["precipitation_probability"].ffill().fillna(0.0)
    )
    df = df.fillna(0.0)

    daily = pd.DataFrame(data["daily"])
    daily["time"] = pd.to_datetime(daily["time"]).dt.date
    daily = daily.set_index("time")
    # The daily endpoint can include a trailing day with no data; keep only
    # the days that actually have hourly values so no null can reach the report.
    daily = daily[daily.index.isin(set(df.index.date))].dropna()

    return df, daily, data.get("current", {}), data.get("current_units", {})


def hhmm(ts, end=False):
    """Format a timestamp; an end that lands on midnight is shown as 24:00."""
    if end and ts.hour == 0 and ts.minute == 0:
        return "24:00"
    return ts.strftime("%H:%M")


def runs(df, mask):
    """Yield (date, start, end, hours) for each run of consecutive True hours."""
    run_id = (mask != mask.shift()).cumsum()
    dates = pd.Series(df.index.date, index=df.index)
    for (date, _), g in df[mask].groupby([dates[mask], run_id[mask]]):
        yield date, g.index[0], g.index[-1] + pd.Timedelta(hours=1), g


def windows(df, mask, peak):
    """Return {date: [(start, end, peak), ...]} for consecutive True hours."""
    out = {}
    for date, start, end, g in runs(df, mask):
        out.setdefault(date, []).append((hhmm(start), hhmm(end, end=True), peak(g)))
    return out


def report(df, daily, current, units):
    temp_unit = units.get("temperature_2m", "°C")

    checks = {
        "RAIN": ((df.precipitation_probability >= RAIN_PROB)
                 | (df.precipitation >= RAIN_MM),
                 lambda g: f"{g.precipitation.max():.1f} mm, "
                           f"{g.precipitation_probability.max():.0f}% chance"),
        "HIGH UV": (df.uv_index >= UV_HIGH,
                    lambda g: f"UV {g.uv_index.max():.1f}"),
        "CLOUDY": (df.cloud_cover >= CLOUD_HIGH,
                   lambda g: f"{g.cloud_cover.max():.0f}% cover"),
        "HIGH WIND": (df.wind_speed_10m >= WIND_HIGH,
                      lambda g: f"{g.wind_speed_10m.max():.0f} km/h, "
                                f"gusts {g.wind_gusts_10m.max():.0f}"),
    }
    results = {k: windows(df, m, p) for k, (m, p) in checks.items()}

    now = current.get("temperature_2m")
    feels = current.get("apparent_temperature")
    if now is not None:
        line = f"Now: {now:.1f}{temp_unit}"
        if feels is not None:
            line += f" (feels like {feels:.1f}{temp_unit})"
        if current.get("time"):
            line += f" at {current['time'].replace('T', ' ')}"
        print(line)

    print(f"Thresholds: rain \u2265{RAIN_PROB}% or \u2265{RAIN_MM} mm, "
          f"UV \u2265{UV_HIGH}, cloud \u2265{CLOUD_HIGH}%, "
          f"wind \u2265{WIND_HIGH} km/h")

    for date in sorted(set(df.index.date)):
        print(f"\n=== {date:%a %d %b %Y} ===")
        if date in daily.index:
            hi = daily.at[date, "temperature_2m_max"]
            lo = daily.at[date, "temperature_2m_min"]
        else:
            day = df[df.index.date == date]
            lo, hi = day.temperature_2m.min(), day.temperature_2m.max()
        print(f"  {'TEMP':<10} low {lo:.1f}{temp_unit} / high {hi:.1f}{temp_unit}")
        day = df[df.index.date == date]
        for label, res in results.items():
            slots = res.get(date)
            if slots:
                text = ", ".join(f"{s}-{e} (peak {p})" for s, e, p in slots)
                print(f"  {label:<10} {text}")
            else:
                # Never print "none": always show the day's real peak value,
                # even when it stays below the threshold.
                print(f"  {label:<10} {checks[label][1](day)}")


def _num(value, ndigits=1):
    return None if value is None else round(float(value), ndigits)


def summarize(place, days):
    """Build a JSON-serialisable forecast summary (used by the Ollama tool)."""
    df, daily, current, units = get_forecast(place, days)
    temp_unit = units.get("temperature_2m", "°C")

    masks = {
        "rain": ((df.precipitation_probability >= RAIN_PROB)
                 | (df.precipitation >= RAIN_MM)),
        "high_uv": df.uv_index >= UV_HIGH,
        "cloudy": df.cloud_cover >= CLOUD_HIGH,
        "high_wind": df.wind_speed_10m >= WIND_HIGH,
    }
    buckets = {}
    for key, mask in masks.items():
        for date, start, end, g in runs(df, mask):
            buckets.setdefault((key, date), []).append((start, end, g))

    def slots(key, date):
        return buckets.get((key, date), [])

    days_out = []
    for date, g in df.groupby(df.index.date):
        lo = (daily.at[date, "temperature_2m_min"]
              if date in daily.index else g.temperature_2m.min())
        hi = (daily.at[date, "temperature_2m_max"]
              if date in daily.index else g.temperature_2m.max())

        rain_runs = slots("rain", date)
        uv_runs = slots("high_uv", date)
        cloud_runs = slots("cloudy", date)
        wind_runs = slots("high_wind", date)

        rain = {
            "is_raining": bool(rain_runs),
            "peak_chance_pct": int(round(float(g.precipitation_probability.max()))),
            "total_mm": _num(g.precipitation.sum(), 2),
            "windows": [{
                "start": hhmm(s), "end": hhmm(e, end=True),
                "max_mm": _num(w.precipitation.max(), 2),
                "peak_chance_pct": int(round(float(w.precipitation_probability.max()))),
            } for s, e, w in rain_runs],
        }
        uv = {
            "is_high": bool(uv_runs),
            "peak_index": _num(g.uv_index.max(), 1),
            "windows": [{
                "start": hhmm(s), "end": hhmm(e, end=True),
                "peak_index": _num(w.uv_index.max(), 1),
            } for s, e, w in uv_runs],
        }
        cloud = {
            "is_cloudy": bool(cloud_runs),
            "peak_cover_pct": int(round(float(g.cloud_cover.max()))),
            "windows": [{
                "start": hhmm(s), "end": hhmm(e, end=True),
                "peak_cover_pct": int(round(float(w.cloud_cover.max()))),
            } for s, e, w in cloud_runs],
        }
        wind = {
            "is_high": bool(wind_runs),
            "peak_kmh": int(round(float(g.wind_speed_10m.max()))),
            "peak_gust_kmh": int(round(float(g.wind_gusts_10m.max()))),
            "windows": [{
                "start": hhmm(s), "end": hhmm(e, end=True),
                "peak_kmh": int(round(float(w.wind_speed_10m.max()))),
                "peak_gust_kmh": int(round(float(w.wind_gusts_10m.max()))),
            } for s, e, w in wind_runs],
        }

        summary = (
            f"{date:%a %d %b}: low {lo:.1f}{temp_unit} / high {hi:.1f}{temp_unit}; "
            f"rain {rain['total_mm']} mm (peak {rain['peak_chance_pct']}%); "
            f"UV {uv['peak_index']}; cloud {cloud['peak_cover_pct']}%; "
            f"wind {wind['peak_kmh']} km/h (gusts {wind['peak_gust_kmh']})"
        )
        # Keep the payload the model sees small: drop empty window lists.
        for block in (rain, uv, cloud, wind):
            if not block["windows"]:
                del block["windows"]
        hit = [label for label, on in (
            ("RAIN", rain["is_raining"]), ("HIGH UV", uv["is_high"]),
            ("CLOUDY", cloud["is_cloudy"]), ("HIGH WIND", wind["is_high"]),
        ) if on]
        if hit:
            summary += " | thresholds hit: " + ", ".join(hit)

        days_out.append({
            "date": date.isoformat(),
            "weekday": f"{date:%a}",
            "temp_min": _num(lo, 1),
            "temp_max": _num(hi, 1),
            "rain": rain,
            "high_uv": uv,
            "cloudy": cloud,
            "high_wind": wind,
            "summary": summary,
        })

    return {
        "location": {
            "name": place.get("name"),
            "region": place.get("admin1"),
            "country": place.get("country"),
            "latitude": place.get("latitude"),
            "longitude": place.get("longitude"),
        },
        "current": {
            "local_time": (current.get("time") or "").replace("T", " "),
            "temperature": _num(current.get("temperature_2m"), 1),
            "feels_like": _num(current.get("apparent_temperature"), 1),
            "unit": temp_unit,
        },
        "thresholds": {
            "rain_chance_pct": RAIN_PROB,
            "rain_mm_per_hour": RAIN_MM,
            "uv_index": UV_HIGH,
            "cloud_cover_pct": CLOUD_HIGH,
            "wind_kmh": WIND_HIGH,
        },
        "days": days_out,
    }


def get_weather(location, period="week"):
    """Tool entry point. Never raises; failures come back as {"error": ...}."""
    period = (period or "week").strip().lower()
    if period not in PERIODS:
        return {"error": f"Unknown period '{period}'. Use one of: day, week, month."}
    try:
        return summarize(geocode(location), PERIODS[period])
    except ValueError as exc:
        return {"error": str(exc)}
    except requests.RequestException as exc:
        return {"error": f"Weather data request failed: {exc}"}


if __name__ == "__main__":
    city = input("City/place: ").strip()
    period = input("Forecast (day/week/month): ").strip().lower()
    if period not in PERIODS:
        raise SystemExit("Choose day, week, or month")

    place = pick_place(city)
    print(f"\nForecast for {place['name']}, {place['country']}")
    if period == "month":
        print("(Hourly forecasts only go 16 days ahead, so 'month' shows 16 days.)")

    df, daily, current, units = get_forecast(place, PERIODS[period])
    report(df, daily, current, units)
