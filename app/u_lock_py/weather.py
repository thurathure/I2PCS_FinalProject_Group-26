import requests

URL = "https://api.open-meteo.com/v1/forecast"

CITIES = {
    # Special Municipalities
    "Taipei City":       (25.03, 121.56),
    "New Taipei City":   (25.01, 121.46),
    "Taoyuan City":      (24.99, 121.30),
    "Taichung City":     (24.15, 120.67),
    "Tainan City":       (23.00, 120.22),
    "Kaohsiung City":    (22.63, 120.30),
    # Provincial Cities
    "Keelung City":      (25.13, 121.74),
    "Hsinchu City":      (24.80, 120.97),
    "Chiayi City":       (23.48, 120.44),
    # Counties
    "Hsinchu County":    (24.83, 121.01),
    "Miaoli County":     (24.56, 120.82),
    "Changhua County":   (24.05, 120.54),
    "Nantou County":     (23.90, 120.68),
    "Yunlin County":     (23.71, 120.54),
    "Chiayi County":     (23.46, 120.29),
    "Pingtung County":   (22.68, 120.48),
    "Yilan County":      (24.75, 121.75),
    "Hualien County":    (23.99, 121.61),
    "Taitung":           (22.76, 121.14),
    "Penghu County":     (23.57, 119.58),
    "Kinmen County":     (24.44, 118.32),
    "Lienchiang County": (26.16, 119.95),
}
DEFAULT_CITY = "Taipei City"

# Hours ahead to scan for rain, and the chance (%) that counts as "rain expected"
FORECAST_HOURS = 12
RAIN_THRESHOLD = 50


def code_to_condition(code):
    if code is None:
        return "cloudy"
    if code >= 95:                                   # thunderstorm (95, 96, 99)
        return "thunderstorm"
    if 51 <= code <= 67 or 71 <= code <= 77 or 80 <= code <= 86:
        return "rain"                                # drizzle, rain, snow, showers
    if code in (0, 1):
        return "sunny"
    if code == 2:
        return "cloudy"
    if code in (3, 45, 48):                          # overcast, fog
        return "dark_cloud"
    return "cloudy"


def _hourly(data):
    h = data["hourly"]
    hours = []
    for i, t in enumerate(h["time"]):
        prob = h["precipitation_probability"][i]
        hours.append({
            "time": t[11:16],                        # "2026-12-20T14:00" -> "14:00"
            "temp": round(h["temperature_2m"][i]),
            "rain_prob": int(prob) if prob is not None else 0,
            "condition": code_to_condition(h["weather_code"][i]),
        })
    return hours


def fetch_weather(city=DEFAULT_CITY):
    lat, lon = CITIES[city]
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        "hourly": "temperature_2m,precipitation_probability,weather_code",
        "forecast_hours": FORECAST_HOURS,
        "timezone": "auto",
    }
    resp = requests.get(URL, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    cur = data["current"]
    hourly = _hourly(data)

    rain_time = None
    for h in hourly:
        if h["rain_prob"] >= RAIN_THRESHOLD or h["condition"] in ("rain", "thunderstorm"):
            rain_time = h["time"]
            break

    condition = code_to_condition(cur["weather_code"])
    raining_now = condition in ("rain", "thunderstorm")

    rain_until = None
    if raining_now:
        for h in hourly:
            if h["condition"] not in ("rain", "thunderstorm") and h["rain_prob"] < RAIN_THRESHOLD:
                rain_until = h["time"]
                break

    return {
        "location": city,
        "temp": round(cur["temperature_2m"]),
        "humidity": round(cur["relative_humidity_2m"]),
        "wind": round(cur["wind_speed_10m"]),        # km/h
        "condition": condition,
        "raining_now": raining_now,
        "rain_until": rain_until,
        "hourly": hourly,
        "rain_time": rain_time,
        "rain_chance": max((h["rain_prob"] for h in hourly), default=0),
    }


if __name__ == "__main__":
    result = fetch_weather(DEFAULT_CITY)
    for key, value in result.items():
        if key != "hourly":
            print(f"{key:12}: {value}")
    print("hourly      :")
    for h in result["hourly"]:
        print("   ", h)