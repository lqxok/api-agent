from pathlib import Path

import pytest

from api_agent.adapters.deepseek import deepseek_model
from api_agent.agent.graph import Agent
from api_agent.config import Settings
from api_agent.evaluation.metrics import ExpectedField, score_run
from api_agent.evaluation.runner import save_pilot
from api_agent.observability.trace import TraceWriter
from api_agent.registry.registry import Registry


@pytest.mark.live
@pytest.mark.asyncio
async def test_deepseek_uses_newly_registered_public_forecast_tool(public_catalog):
    settings = Settings()
    if not settings.deepseek_api_key or not settings.deepseek_model:
        pytest.skip("Set DeepSeek API key and model to run the public agent pilot")
    catalog, executor, _ = public_catalog
    sources = {source.source_id: source for source in catalog.sources()}
    registry = Registry()
    registry.register(sources["geo"])
    writer = TraceWriter(Path("data/traces/live"), secrets=(settings.deepseek_api_key.get_secret_value(),))
    agent = Agent(registry, executor, deepseek_model(settings), trace=writer)
    assert set(registry.snapshot()) == {"geo_search_cities"}
    registry.register(sources["weather"])
    exposed = registry.snapshot()
    result = await agent.run(
        "Find Berlin, Germany using the geocoding API. Use only its first result (request one result). "
        "Then obtain today's hourly temperature_2m forecast for its returned latitude and longitude "
        "with forecast_days=1. Use the coordinates from that response rather than remembered values. "
        "Tell me when the forecast has been retrieved."
    )
    saved_observation = any(
        step.tool == "weather_get_v1_forecast" and step.status_code == 200
        and isinstance(step.result, dict)
        and bool(step.result.get("hourly", {}).get("temperature_2m"))
        for step in result.steps
    )
    gold = (
        ExpectedField(0, "name", equals="Berlin"),
        ExpectedField(1, "latitude", result_step=0, result_path=("results", 0, "latitude"), numeric=True),
        ExpectedField(1, "longitude", result_step=0, result_path=("results", 0, "longitude"), numeric=True),
        ExpectedField(1, "forecast_days", equals=1),
    )
    expected = ("geo_search_cities", "weather_get_v1_forecast")
    score = score_run(result, expected, gold, outcome_passed=saved_observation)
    forecast = exposed["weather_get_v1_forecast"][0]
    report = save_pilot(
        Path("data/evaluations"), "public-geocode-forecast-v1", [score],
        model=settings.deepseek_model,
        source_hashes={name: sources[name].document_hash for name in ("geo", "weather")},
        spec_assertions=[
            set(exposed) == set(expected),
            {"latitude", "longitude"}.issubset(forecast.execution_schema["required"]),
            {"latitude", "longitude"}.issubset(forecast.model_schema["required"]),
            "apikey" not in forecast.execution_schema["properties"],
            forecast.execution_schema["properties"]["hourly"]["type"] == "array",
        ],
    )
    assert score["task_completed"], f"{report.name}: {result.termination}; {result.answer}"
    assert score["sequence_exact"], f"{report.name}: {[step.tool for step in result.steps]}"
    assert score["parameter_fields"]["value"] == 1, report.name
