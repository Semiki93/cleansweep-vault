"""Clicks through the real interface in Chromium using the demo folders."""
import os
import pathlib

import pytest

playwright = pytest.importorskip("playwright.sync_api")
SHOTS = pathlib.Path(os.environ.get("SCREENSHOT_DIR", "screenshots"))


def test_full_flow(server, demo, fake_trash, monkeypatch):
    from cleansweep import server as module

    monkeypatch.setattr(module, "locations", lambda: {
        "locations": [{"path": str(demo), "label": "Demo", "default": True}]})
    SHOTS.mkdir(parents=True, exist_ok=True)
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1200, "height": 850})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"http://{server.host}/launch?code={server.new_code()}")
        page.screenshot(path=SHOTS / "1-folders.png")
        page.get_by_role("button", name="Start scan").click()
        page.get_by_role("button", name="Review safe items").wait_for()
        page.screenshot(path=SHOTS / "2-dashboard.png")

        page.get_by_role("button", name="Movies & series").click()
        page.get_by_text("Some.Film.2019.1080p.BluRay.x264.mkv", exact=True).wait_for()
        assert page.get_by_text("setup.exe", exact=True).count() == 0
        page.screenshot(path=SHOTS / "2b-movies.png")
        page.get_by_role("button", name="Dashboard", exact=True).click()
        page.get_by_role("button", name="Review safe items").click()
        page.get_by_text("setup.exe", exact=True).wait_for()
        page.get_by_role("button", name="Select all matching").click()
        page.get_by_role("button", name="Remove ").click()
        page.screenshot(path=SHOTS / "3-confirm.png")
        page.locator("dialog").get_by_role("button", name="Remove", exact=True).click()
        page.get_by_role("heading", name="removed").wait_for()
        page.screenshot(path=SHOTS / "4-summary.png")
        assert "false" not in page.locator("main").inner_text()
        assert not (demo / "Downloads" / "setup.exe").exists()

        page.get_by_role("button", name="Duplicates").click()
        page.get_by_role("heading", name="3 identical files").wait_for()
        page.screenshot(path=SHOTS / "5-duplicates.png")
        page.get_by_role("button", name="Project & program files (1)").click()
        page.get_by_text("helper.js", exact=True).first.wait_for()
        assert page.get_by_role("button", name="No copies selected").is_disabled()
        page.screenshot(path=SHOTS / "5b-projects.png")
        page.get_by_role("button", name="Not duplicates (1)").click()
        page.get_by_role("heading", name="checksums differ").wait_for()
        page.screenshot(path=SHOTS / "5c-different.png")
        page.get_by_role("button", name="Similar photos").click()
        page.get_by_role("button", name="Look for similar photos").click()
        page.get_by_role("heading", name="2 similar photos").wait_for()
        for _ in range(50):
            loaded = page.evaluate("[...document.querySelectorAll('.thumb img')].filter((i) => i.naturalWidth).length")
            if loaded == 2:
                break
            page.wait_for_timeout(100)
        assert loaded == 2
        page.screenshot(path=SHOTS / "5d-similar.png")
        page.get_by_role("button", name="Enlarge garden.png").click()
        page.locator("dialog img").wait_for()
        page.locator("dialog").get_by_role("button", name="Close").click()
        page.get_by_role("button", name="Largest").click()
        page.get_by_role("button", name="demo").first.click()
        page.get_by_role("button", name="Up one level").wait_for()
        page.screenshot(path=SHOTS / "5e-largest.png")
        page.get_by_role("button", name="Duplicates", exact=True).click()
        page.get_by_role("button", name="Duplicates (1)", exact=True).click()
        page.get_by_role("heading", name="3 identical files").wait_for()
        page.get_by_label("Remove").nth(1).check()
        page.get_by_role("button", name="Merge: remove 2 copies").click()
        page.locator("dialog").get_by_role("checkbox").check()
        page.locator("dialog").get_by_role("button", name="Merge").click()
        page.get_by_role("heading", name="removed").wait_for()
        assert (demo / "Photos" / "2023" / "Vacation" / "sunset.jpg").exists()
        assert not (demo / "Family" / "sunset copy.jpg").exists()

        page.get_by_role("button", name="History").click()
        page.get_by_role("button", name="Restore").first.wait_for()
        page.screenshot(path=SHOTS / "5f-history.png")
        page.set_viewport_size({"width": 390, "height": 800})
        page.get_by_role("button", name="Dashboard", exact=True).click()
        page.get_by_role("button", name="Review safe items").wait_for()
        page.screenshot(path=SHOTS / "6-narrow.png")

        page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        context.set_offline(True)
        page.reload()
        page.get_by_role("heading", name="Start CleanSweep first").wait_for()

        context.set_offline(False)
        page.reload()
        page.get_by_role("button", name="Quit").click()
        page.get_by_role("heading", name="CleanSweep is closed").wait_for()
        assert not errors
        browser.close()
