import requests

CITY = "Cartagena,Colombia"

def get_weather() -> dict:
    try:
        r = requests.get(f"https://wttr.in/{CITY}?format=j1", timeout=6)
        d = r.json()["current_condition"][0]
        return {
            "status": "ok",
            "city":        "Cartagena",
            "temp_c":      d["temp_C"],
            "feels_c":     d["FeelsLikeC"],
            "description": d["weatherDesc"][0]["value"],
            "humidity":    d["humidity"],
            "wind_kmph":   d["windspeedKmph"],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
