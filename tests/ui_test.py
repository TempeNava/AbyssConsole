"""Headless-browser click-through with screenshots. Run: python3 tests/ui_test.py [outdir]"""
import sys
from pathlib import Path

src = (Path(__file__).parent / "run_test.py").read_text()
exec(compile(src.split("bad = []")[0], "setup", "exec"))  # same fake laptop and running panel
from playwright.sync_api import sync_playwright

out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"); out.mkdir(exist_ok=True, parents=True)
errors = []
try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 820})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and "401" not in m.text and errors.append(m.text))
        page.goto(U)
        page.fill("input[type=password]", "correct horse"); page.screenshot(path=out / "1-login.png")
        page.click("text=Log in"); page.wait_for_selector(".servers")
        page.wait_for_timeout(500); page.screenshot(path=out / "2-dashboard.png")
        page.click(".server-tile"); page.wait_for_selector("text=Start")
        page.click("button:has-text('Start')"); page.wait_for_selector("text=Join with"); page.wait_for_selector("text=Alice")
        page.screenshot(path=out / "3-overview.png")
        for tab in ["Console", "Players", "Statistics", "World", "Backups", "Mods", "Options", "Update"]:
            page.click(f".tabs >> text={tab}"); page.wait_for_timeout(700); page.screenshot(path=out / f"tab-{tab.lower()}.png")
        page.click(".tabs >> text=Backups"); page.click("text=Back up now"); page.wait_for_selector(".job.done", timeout=10000); page.wait_for_selector("td.mono")
        page.screenshot(path=out / "backup-done.png")
        # Discord link, then statistics with a week of invented activity
        page.click("a.item:has-text('Discord')"); page.wait_for_selector("text=Not connected"); page.screenshot(path=out / "discord-off.png")
        page.fill("input[type=url]", "http://127.0.0.1:18998/api/webhooks/1/secret"); page.click("button:has-text('Connect Discord')")
        page.wait_for_selector("text=Connected", timeout=15000); page.wait_for_selector("text=What the status card shows")
        page.uncheck("label:has-text('Free disk space') input"); page.select_option("select >> nth=0", "600") if False else None
        page.click("button:has-text('Save settings')"); page.wait_for_selector("text=Saved."); page.screenshot(path=out / "discord-on.png", full_page=True)
        import random, math; random.seed(3); now = int(time.time()); ev = [{"t": now - 8 * 86400, "k": "ready", "load": 120}]
        for d in range(7, 0, -1):
            for who in ("Alice", "Bob", "Cleo"):
                if random.random() < .75:
                    start = now - d * 86400 + random.choice([16, 18, 19, 20, 21]) * 3600 % 86400 + random.randint(0, 3000); ev += [{"t": start, "k": "join", "p": who}, {"t": start + random.randint(1800, 9000), "k": "leave", "p": who}]
            for i in range(0, 60, 6): ev.append({"t": now - d * 86400 + i * 1200, "k": "sample", "players": random.randint(0, 3), "tps": round(random.uniform(17.5, 20), 1), "ram": 5000})
        ev.append({"t": now - 3 * 86400, "k": "crash"}); ev.append({"t": now - 3 * 86400 + 200, "k": "start"}); ev.append({"t": now - 3 * 86400 + 300, "k": "ready", "load": 100})
        (H / ".config/mc-discord/stats").mkdir(parents=True, exist_ok=True); (H / ".config/mc-discord/stats/old.jsonl").write_text("\n".join(json.dumps(e) for e in sorted(ev, key=lambda e: e["t"])) + "\n")
        page.goto(U + "/#/server/old/statistics"); page.wait_for_selector("text=Who played most"); page.wait_for_selector("text=Leaderboard")
        page.screenshot(path=out / "statistics.png", full_page=True)
        page.set_viewport_size({"width": 390, "height": 800}); page.wait_for_timeout(300); page.screenshot(path=out / "statistics-mobile.png"); page.set_viewport_size({"width": 1280, "height": 820})
        page.click("text=New server"); page.wait_for_selector("text=Server zip"); page.screenshot(path=out / "new.png")
        page.fill("input[placeholder='my-pack']", "ui-made"); page.click(".picker .opt:has-text('pack.zip')"); page.check("text=I accept the Minecraft EULA")
        page.click("button:has-text('Create server')"); page.wait_for_url("**/server/ui-made**"); page.wait_for_selector(".job.done", timeout=10000)
        assert (Q / "ui-made.container").exists(), "server not created"
        page.click("text=Settings"); page.wait_for_selector("text=CurseForge API key"); page.screenshot(path=out / "settings.png")
        page.set_viewport_size({"width": 390, "height": 800}); page.goto(U + "/#/server/old"); page.wait_for_timeout(1000); page.screenshot(path=out / "mobile.png")
        page.evaluate("document.documentElement.dataset.theme='light'"); page.set_viewport_size({"width": 1280, "height": 820}); page.wait_for_timeout(300); page.screenshot(path=out / "light.png")
        browser.close()
finally:
    srv.terminate()
print("errors:", errors or "none")
sys.exit(1 if errors else 0)
