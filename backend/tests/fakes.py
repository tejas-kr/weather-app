"""In-memory fakes for the provider ports."""

from backend.agent.schemas import AgentResult, WeatherResponse


def sample_weather() -> WeatherResponse:
    return WeatherResponse.model_validate({
        "location": {
            "name": "Delhi",
            "region": "Delhi",
            "country": "India",
            "latitude": 28.65,
            "longitude": 77.23,
        },
        "current": {
            "local_time": "2026-11-03 19:00",
            "temperature": 23.7,
            "feels_like": 24.9,
            "unit": "°C",
        },
        "thresholds": {
            "rain_chance_pct": 50,
            "rain_mm_per_hour": 0.2,
            "uv_index": 6,
            "cloud_cover_pct": 70,
            "wind_kmh": 30,
        },
        "days": [{
            "date": "2026-11-03",
            "weekday": "Tue",
            "temp_min": 18.6,
            "temp_max": 28.8,
            "rain": {"is_raining": False, "peak_chance_pct": 0, "total_mm": 0.0},
            "high_uv": {"is_high": False, "peak_index": 4.8},
            "cloudy": {"is_cloudy": False, "peak_cover_pct": 0},
            "high_wind": {"is_high": False, "peak_kmh": 10, "peak_gust_kmh": 25},
            "summary": (
                "Tue 03 Nov: low 18.6°C / high 28.8°C; rain 0.0 mm (peak 0%); "
                "UV 4.8; cloud 0%; wind 10 km/h (gusts 25)"
            ),
        }],
    })


class FakeWeatherProvider:
    def __init__(self, data=None, error=None):
        self.data = data or sample_weather()
        self.error = error
        self.calls = []

    async def forecast(self, location, period):
        self.calls.append((location, period))
        if self.error is not None:
            raise self.error
        return self.data


class FakeRunner:
    model = "fake-model"

    def __init__(self):
        self.questions = []

    async def ask(self, question):
        self.questions.append(question)
        return AgentResult(answer=f"answer to: {question}", model=self.model)
