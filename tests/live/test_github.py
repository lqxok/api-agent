import pytest


@pytest.mark.live
@pytest.mark.asyncio
async def test_github_official_spec_executes_readonly_user_lookup(public_catalog, record_public_request):
    catalog, executor, trace = public_catalog
    tool, source = catalog.snapshot({"github"})["github_users_get_by_username"]
    result = await record_public_request(executor, trace, tool, source, {"username": "octocat"})
    assert result.status_code == 200
    assert result.content["login"].lower() == "octocat"
    assert isinstance(result.content["id"], int)
