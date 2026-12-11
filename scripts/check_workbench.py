"""Browser acceptance test for the real public GitHub interview demo."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
TASK = (
    "Search GitHub for AI video generation projects using the query "
    "topic:video-generation license:mit. Sort by stars descending and request one result. "
    "Then use the returned first repository's owner and name to fetch its details. "
    "Report its full name, stars, SPDX license and URL."
)


def main() -> None:
    """Use an isolated Edge profile and preserve screenshots of the actual UI."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    screenshots = ROOT / "docs" / "images"
    screenshots.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", chromium_sandbox=True)
        context = browser.new_context(viewport={"width": 1450, "height": 970}, device_scale_factor=1)
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        page.goto(args.base, wait_until="domcontentloaded")
        expect(page.locator("#status")).to_have_text("Model ready")
        expect(page.get_by_label("demo_video", exact=True)).to_have_count(0)
        page.locator("#spec-file").set_input_files(ROOT / "configs" / "github-video-demo.yaml")
        page.locator("#source-id").fill("demo_video")
        with page.expect_response(lambda response: response.url.endswith("/api/sources/import")) as imported:
            page.get_by_role("button", name="Import source").click()
        assert imported.value.ok and imported.value.json()["changed"]
        expect(page.locator("#import-status")).to_have_text("Imported 2 tools.")
        search = page.locator("#tools summary").get_by_text("demo_video_search_projects", exact=True)
        search.click()
        expect(page.locator("#tools pre:visible")).to_contain_text('"q"')
        expect(page.locator("#tools pre:visible")).to_contain_text('"required"')
        for source in page.locator('input[name="source"]').all():
            source.set_checked(source.get_attribute("value") == "demo_video")
        page.locator("#task").fill(TASK)
        page.screenshot(path=screenshots / "workbench-schema.png", full_page=True)

        with page.expect_response(
            lambda response: response.url.endswith("/api/runs") and response.request.method == "POST",
            timeout=110_000,
        ) as ran:
            page.get_by_role("button", name="Run task").click()
        payload = ran.value.json()
        assert ran.value.ok and payload["termination"] == "completed", payload.get("termination")
        search_step, detail_step = payload["steps"]
        assert search_step["tool"] == "demo_video_search_projects"
        assert detail_step["tool"] == "demo_video_get_project"
        assert search_step["status_code"] == detail_step["status_code"] == 200
        first = search_step["result"]["items"][0]
        assert detail_step["arguments"]["owner"] == first["owner"]["login"]
        assert detail_step["arguments"]["repo"] == first["name"]
        assert detail_step["result"]["full_name"] == first["full_name"]
        expect(page.locator("#answer")).to_contain_text(first["full_name"])
        expect(page.locator("#run-status")).to_contain_text("completed")
        expect(page.locator("#trace li")).not_to_have_count(0)
        expect(page.locator("#trace")).to_contain_text("tool_call_completed")
        expect(page.locator("#trace")).to_contain_text(detail_step["tool"])
        for summary in page.locator("#trace summary").filter(has_text="tool_call_started").all():
            summary.click()
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=screenshots / "workbench-run.png", full_page=True)
        assert not errors, errors
        print(f"Browser import, schema, live run and trace OK. Run ID: {payload['run_id']}")
        print(f"Selected repository: {first['full_name']}")
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
