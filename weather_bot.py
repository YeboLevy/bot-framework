"""
╔══════════════════════════════════════════════════════════════════════╗
║                         WEATHER BOT                                 ║
║         Example bot built on the Bot Framework                      ║
╚══════════════════════════════════════════════════════════════════════╝

WHAT THIS DEMONSTRATES:
    - How to inherit from BaseBot
    - How to use self.fetch_api() with real parameters
    - How to implement all 3 lifecycle methods
    - How to use self.build_email_html() for structured emails
    - How to use self.should_send_today() for scheduling
    - How to use self.save_report() for archiving

DATA SOURCE:
    Open-Meteo (https://open-meteo.com/)
    Free, no API key required, very reliable.
    Provides: current weather, hourly forecasts, daily summaries.

HOW TO RUN:
    python3 weather_bot.py
    python3 weather_bot.py --force-email     ← Send email regardless of day
    python3 weather_bot.py --city cape-town  ← Choose a city (see CITIES below)
"""

import argparse
import sys
from datetime import datetime

# ── This is the one import that connects us to the framework ────────────────
#
#    "from bot_framework import BaseBot" works because:
#      1. bot_framework.py is in the same directory as this file
#      2. Python looks in the current directory first when importing
#
#    If bot_framework.py were somewhere else you'd adjust sys.path or use
#    a package install.
#
from bot_framework import BaseBot


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# CITY PRESETS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CITIES = {
    "cape-town":     {"lat": -33.93, "lon": 18.42,  "name": "Cape Town, South Africa", "tz": "Africa/Johannesburg"},
    "johannesburg":  {"lat": -26.20, "lon": 28.04,  "name": "Johannesburg, South Africa", "tz": "Africa/Johannesburg"},
    "durban":        {"lat": -29.86, "lon": 31.02,  "name": "Durban, South Africa", "tz": "Africa/Johannesburg"},
    "london":        {"lat": 51.51,  "lon": -0.13,  "name": "London, UK", "tz": "Europe/London"},
    "new-york":      {"lat": 40.71,  "lon": -74.01, "name": "New York, USA", "tz": "America/New_York"},
}

# WMO weather codes → human-readable descriptions
# (Open-Meteo uses WMO standard weather codes)
WMO_CODES = {
    0: "Clear sky ☀️",
    1: "Mainly clear 🌤",  2: "Partly cloudy ⛅", 3: "Overcast ☁️",
    45: "Foggy 🌫",        48: "Icy fog 🌫",
    51: "Light drizzle 🌦", 53: "Drizzle 🌦",      55: "Heavy drizzle 🌧",
    61: "Light rain 🌧",   63: "Rain 🌧",           65: "Heavy rain 🌧",
    71: "Light snow 🌨",   73: "Snow 🌨",           75: "Heavy snow ❄️",
    80: "Rain showers 🌦", 81: "Showers 🌦",        82: "Violent showers ⛈",
    95: "Thunderstorm ⛈", 96: "Hail storm ⛈",      99: "Heavy hail ⛈",
}

def weather_description(code: int) -> str:
    return WMO_CODES.get(code, f"Conditions (code {code})")

def wind_direction_label(degrees: float) -> str:
    """Convert wind degrees to compass label (N, NE, E, ...)."""
    if degrees is None:
        return "—"
    dirs = ["N","NNE","NE","ENE","E","ESE","SE","SSE",
            "S","SSW","SW","WSW","W","WNW","NW","NNW"]
    return dirs[round(degrees / 22.5) % 16]

def feels_like_label(temp_c: float) -> str:
    """Simple 'feels like' description from temperature."""
    if temp_c >= 32:  return "Very hot 🥵"
    if temp_c >= 26:  return "Hot ☀️"
    if temp_c >= 20:  return "Warm 😊"
    if temp_c >= 14:  return "Mild 🧥"
    if temp_c >= 6:   return "Cool 🧣"
    return "Cold 🥶"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# THE BOT
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class WeatherBot(BaseBot):
    """
    Daily weather briefing bot.

    HOW INHERITANCE WORKS HERE:
        WeatherBot inherits everything from BaseBot:
            ✓ self.fetch_api()         ← use it without rewriting it
            ✓ self.send_email()        ← use it without rewriting it
            ✓ self.log()               ← use it without rewriting it
            ✓ self.save_report()       ← use it without rewriting it
            ✓ self.build_email_html()  ← use it without rewriting it
            ✓ self.should_send_today() ← use it without rewriting it
            ✓ self.run()               ← calls gather → process → generate

        WeatherBot only adds what's unique to weather:
            ✓ gather_data()    ← fetch Open-Meteo API
            ✓ process_data()   ← parse temperatures, winds, descriptions
            ✓ generate_report()← build email & save report

    HOW TO EXTEND THIS FOR YOUR OWN BOT:
        Copy this file, rename the class, swap gather_data() to hit your API,
        update process_data() for your data shape, update generate_report()
        for your email content. That's it.
    """

    def __init__(self, city_key: str = "cape-town", force_email: bool = False):
        """
        Args:
            city_key    : Key from the CITIES dict above.
            force_email : If True, send email regardless of what day it is.
        """
        # ── Call the parent constructor first ─────────────────────────────
        #
        # super().__init__(...) runs BaseBot's __init__, which sets up:
        #   - logging
        #   - email credentials from .env
        #   - reports directory
        #
        # Always call super().__init__() before anything else in your __init__.
        #
        super().__init__(
            bot_name="weather-bot",
            env_path="../cape-town-surf-app/.env",   # Reuse existing .env
        )

        # ── Store bot-specific config ─────────────────────────────────────
        city = CITIES.get(city_key, CITIES["cape-town"])
        self.city_key    = city_key
        self.city_name   = city["name"]
        self.lat         = city["lat"]
        self.lon         = city["lon"]
        self.timezone    = city["tz"]
        self.force_email = force_email

        # Send emails on weekdays (Mon–Fri)
        self.email_days = [0, 1, 2, 3, 4]

        self.log(f"City: {self.city_name}  ({self.lat}, {self.lon})")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 1: GATHER DATA
    # ─────────────────────────────────────────────────────────────────────────

    def gather_data(self) -> dict:
        """
        Fetch weather data from Open-Meteo.

        WHY TWO API CALLS?
            Open-Meteo separates current conditions (right now) from
            hourly/daily forecasts. Two calls = more specific, cleaner data.

        Returns:
            {
                "current":   {temperature, wind_speed, wind_direction, ...},
                "hourly":    {time[], temperature_2m[], wind_speed_10m[], ...},
                "daily":     {time[], temperature_2m_max[], ...},
            }
        """
        BASE = "https://api.open-meteo.com/v1/forecast"
        common_params = {
            "latitude":  self.lat,
            "longitude": self.lon,
            "timezone":  self.timezone,
        }

        self.log(f"Fetching current conditions for {self.city_name}...")
        forecast = self.fetch_api(BASE, params={
            **common_params,
            # current: snapshot of right now
            "current": [
                "temperature_2m",
                "relative_humidity_2m",
                "apparent_temperature",
                "weather_code",
                "wind_speed_10m",
                "wind_direction_10m",
                "wind_gusts_10m",
            ],
            # hourly: next 24 hours (we'll slice to just today)
            "hourly": [
                "temperature_2m",
                "precipitation_probability",
                "wind_speed_10m",
                "wind_direction_10m",
                "weather_code",
            ],
            # daily: today + next 2 days
            "daily": [
                "weather_code",
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_sum",
                "wind_speed_10m_max",
                "wind_direction_10m_dominant",
                "sunrise",
                "sunset",
            ],
            "forecast_days": 3,
            "wind_speed_unit": "kmh",    # ← km/h not knots
        })

        return {
            "current": forecast.get("current", {}),
            "hourly":  forecast.get("hourly", {}),
            "daily":   forecast.get("daily", {}),
        }

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 2: PROCESS DATA
    # ─────────────────────────────────────────────────────────────────────────

    def process_data(self, raw: dict) -> dict:
        """
        Turn the raw API response into human-readable structured data.

        WHY A SEPARATE PROCESS STEP?
            Keeps concerns separated:
                gather_data()   = "fetch the raw numbers"
                process_data()  = "turn numbers into meaning"
                generate_report()= "turn meaning into output"

            This makes it easy to test each step independently.
        """
        current = raw["current"]
        hourly  = raw["hourly"]
        daily   = raw["daily"]

        # ── Current conditions ────────────────────────────────────────────
        temp        = current.get("temperature_2m")
        feels       = current.get("apparent_temperature")
        humidity    = current.get("relative_humidity_2m")
        wind_spd    = current.get("wind_speed_10m")
        wind_dir    = current.get("wind_direction_10m")
        wind_gust   = current.get("wind_gusts_10m")
        wx_code     = current.get("weather_code", 0)
        updated_at  = current.get("time", "")

        self.log(f"Current: {temp}°C, {weather_description(wx_code)}")

        # ── Today's hourly forecast (next 12 hours, daytime only) ─────────
        now_hour = datetime.now().hour
        hourly_rows = []
        times   = hourly.get("time", [])
        h_temps = hourly.get("temperature_2m", [])
        h_winds = hourly.get("wind_speed_10m", [])
        h_wdirs = hourly.get("wind_direction_10m", [])
        h_prec  = hourly.get("precipitation_probability", [])
        h_codes = hourly.get("weather_code", [])

        for i, t in enumerate(times):
            # Only today's upcoming daytime hours (6am–9pm)
            dt = datetime.fromisoformat(t)
            if dt.date() != datetime.now().date():
                continue
            if dt.hour < max(now_hour, 6) or dt.hour > 21:
                continue

            hourly_rows.append({
                "Time":          dt.strftime("%H:%M"),
                "Temp":          f"{h_temps[i]:.0f}°C" if i < len(h_temps) else "—",
                "Conditions":    weather_description(h_codes[i]) if i < len(h_codes) else "—",
                "Wind":          f"{h_winds[i]:.0f} km/h {wind_direction_label(h_wdirs[i])}" if i < len(h_winds) else "—",
                "Rain chance":   f"{h_prec[i]}%" if i < len(h_prec) else "—",
            })

        # ── 3-day daily summary ───────────────────────────────────────────
        daily_rows = []
        d_times = daily.get("time", [])
        d_max   = daily.get("temperature_2m_max", [])
        d_min   = daily.get("temperature_2m_min", [])
        d_codes = daily.get("weather_code", [])
        d_rain  = daily.get("precipitation_sum", [])
        d_wmax  = daily.get("wind_speed_10m_max", [])
        d_wdir  = daily.get("wind_direction_10m_dominant", [])
        d_rise  = daily.get("sunrise", [])
        d_set   = daily.get("sunset", [])

        for i, t in enumerate(d_times):
            dt = datetime.fromisoformat(t)
            label = (
                "Today"    if i == 0 else
                "Tomorrow" if i == 1 else
                dt.strftime("%A")
            )
            rise = datetime.fromisoformat(d_rise[i]).strftime("%H:%M") if i < len(d_rise) else "—"
            sset = datetime.fromisoformat(d_set[i]).strftime("%H:%M")  if i < len(d_set)  else "—"

            daily_rows.append({
                "Day":        label,
                "Conditions": weather_description(d_codes[i]) if i < len(d_codes) else "—",
                "High / Low": f"{d_max[i]:.0f}°C / {d_min[i]:.0f}°C" if i < len(d_max) else "—",
                "Rain":       f"{d_rain[i]:.1f}mm" if i < len(d_rain) else "—",
                "Wind":       f"{d_wmax[i]:.0f} km/h {wind_direction_label(d_wdir[i])}" if i < len(d_wmax) else "—",
                "Sunrise":    rise,
                "Sunset":     sset,
            })

        # ── Surf reminder for Cape Town ────────────────────────────────────
        surf_note = None
        if "cape-town" in self.city_key:
            if wind_dir is not None:
                wlabel = wind_direction_label(wind_dir)
                if wlabel in ("NW", "WNW", "W", "NNW"):
                    surf_note = f"🏄 Offshore wind ({wlabel} {wind_spd:.0f} km/h) — could be good surf conditions at Muizenberg!"
                elif wlabel in ("SE", "SSE", "ESE"):
                    surf_note = f"🌊 Onshore SE wind ({wind_spd:.0f} km/h) — expect choppy conditions. Check the forecast."

        return {
            "city":          self.city_name,
            "temperature":   temp,
            "feels_like":    feels,
            "feels_label":   feels_like_label(feels or temp or 20),
            "humidity":      humidity,
            "wind_speed":    wind_spd,
            "wind_dir":      wind_dir,
            "wind_label":    wind_direction_label(wind_dir),
            "wind_gusts":    wind_gust,
            "conditions":    weather_description(wx_code),
            "updated_at":    updated_at,
            "hourly_rows":   hourly_rows,
            "daily_rows":    daily_rows,
            "surf_note":     surf_note,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 3: GENERATE REPORT
    # ─────────────────────────────────────────────────────────────────────────

    def generate_report(self, results: dict) -> str:
        """
        Build the email and terminal summary from processed data.

        WHAT WE DO HERE:
            1. Print a clean summary to the terminal (always)
            2. Build an HTML email using self.build_email_html()
            3. Send the email if today is a weekday (or --force-email)
            4. Save the data to a JSON report file
        """
        r = results

        # ── Terminal summary ──────────────────────────────────────────────
        summary_lines = [
            f"☀️  WEATHER REPORT — {r['city'].upper()}",
            f"{'─' * 48}",
            f"  Now:   {r['temperature']}°C — {r['conditions']}",
            f"  Feels: {r['feels_like']}°C ({r['feels_label']})",
            f"  Wind:  {r['wind_speed']} km/h {r['wind_label']} (gusts {r['wind_gusts']} km/h)",
            f"  Humidity: {r['humidity']}%",
        ]
        if r.get("surf_note"):
            summary_lines.append(f"\n  {r['surf_note']}")
        summary_lines.append(f"{'─' * 48}")
        for day in r["daily_rows"]:
            summary_lines.append(
                f"  {day['Day']:<10} {day['Conditions']:<25} {day['High / Low']}"
            )
        summary = "\n".join(summary_lines)

        # ── Build email ───────────────────────────────────────────────────
        #
        # self.build_email_html() takes a title and a list of sections.
        # Each section is a dict with optional keys:
        #   "heading"  → <h2> heading
        #   "content"  → paragraph or raw HTML
        #   "alert"    → styled alert box
        #   "table"    → list of dicts → rendered as a table
        #
        sections = [
            {
                "heading": f"Current Conditions — {r['city']}",
                "content": f"""
                    <p style="font-size:42px; font-weight:bold; margin:8px 0; font-family:monospace;">
                        {r['temperature']}°C
                    </p>
                    <p>{r['conditions']}</p>
                    <p>Feels like <strong>{r['feels_like']}°C</strong> · {r['feels_label']}</p>
                    <p>
                        💨 Wind: <strong>{r['wind_speed']} km/h {r['wind_label']}</strong>
                        (gusts to {r['wind_gusts']} km/h) &nbsp;·&nbsp;
                        💧 Humidity: <strong>{r['humidity']}%</strong>
                    </p>
                """
            },
        ]

        # Optional surf note for Cape Town
        if r.get("surf_note"):
            sections.append({"alert": r["surf_note"]})

        # Hourly table for today
        if r["hourly_rows"]:
            sections.append({
                "heading": "Today's Hourly Forecast",
                "table": r["hourly_rows"],
            })

        # 3-day summary table
        if r["daily_rows"]:
            sections.append({
                "heading": "3-Day Outlook",
                "table": r["daily_rows"],
            })

        html = self.build_email_html(
            title=f"🌤 Weather Briefing — {r['city']}",
            sections=sections,
            accent_color="#0077b6",
        )

        # ── Send email (weekdays, or if forced) ───────────────────────────
        should_email = self.force_email or self.should_send_today(self.email_days)
        if should_email:
            day_name = datetime.now().strftime("%A")
            subject  = f"🌤 {r['city']} Weather — {day_name} {r['temperature']}°C — {r['conditions']}"
            self.send_email(subject, html)
        else:
            day_name = datetime.now().strftime("%A")
            self.log(f"No email today ({day_name}). Sends Mon–Fri. Use --force-email to override.")

        # ── Save JSON report ───────────────────────────────────────────────
        self.save_report(r)

        return summary


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ENTRY POINT
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

if __name__ == "__main__":
    """
    HOW ARGPARSE WORKS:
        argparse is Python's built-in library for handling command-line arguments.

        After calling parser.parse_args(), accessing args.force_email gives you
        True if --force-email was passed, False otherwise.

    Usage:
        python3 weather_bot.py
        python3 weather_bot.py --force-email
        python3 weather_bot.py --city johannesburg
        python3 weather_bot.py --city london --force-email
    """
    parser = argparse.ArgumentParser(description="Weather briefing bot")
    parser.add_argument(
        "--force-email",
        action="store_true",
        help="Send email regardless of which day it is"
    )
    parser.add_argument(
        "--city",
        choices=list(CITIES.keys()),
        default="cape-town",
        help="City to fetch weather for (default: cape-town)"
    )
    args = parser.parse_args()

    # ── Instantiate and run the bot ───────────────────────────────────────
    #
    # This is all you need to run a bot built on the framework:
    #   1. Create it (passes config to __init__)
    #   2. Call .run() (handles the full lifecycle)
    #
    bot = WeatherBot(city_key=args.city, force_email=args.force_email)
    success = bot.run()
    sys.exit(0 if success else 1)
