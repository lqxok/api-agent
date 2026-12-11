import pytest

from api_agent.execution.errors import AgentError


@pytest.mark.live
@pytest.mark.asyncio
async def test_open_meteo_official_spec_handles_query_array_and_http_400(public_catalog, record_public_request):
    catalog, executor, trace = public_catalog
    tool, source = catalog.snapshot({"weather"})["weather_get_v1_forecast"]
    arguments = {
        "latitude": "52.52", "longitude": "13.41",
        "hourly": ["temperature_2m", "relative_humidity_2m"], "forecast_days": 1,
    }
    result = await record_public_request(executor, trace, tool, source, arguments)
    assert result.status_code == 200
    assert result.content["hourly"]["temperature_2m"]
    assert result.content["hourly"]["relative_humidity_2m"]
    bad_args = {**arguments, "latitude": "95"}
    for attempt in range(2):
        with pytest.raises(AgentError) as error:
            await record_public_request(executor, trace, tool, source, bad_args)
        if error.value.code == "upstream_unreachable" and attempt == 0:
            continue
        assert str(error.value) == "Upstream returned HTTP 400."
        assert error.value.correctable is True
        break
