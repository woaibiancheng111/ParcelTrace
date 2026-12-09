"""Real browser -> FastAPI -> temp SQLite. Does not mutate the demo database."""

import os
import sys
import tempfile
import time
import subprocess
import socket
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "parcel.api:app", "--port", str(port)],
        cwd=ROOT,
        env={**os.environ, "PARCEL_DB": str(Path(tmp) / "db"), "PARCEL_MODEL_URL": ""},
    )
    try:
        for i in range(80):
            try:
                with urllib.request.urlopen(url + "/health", timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel=os.getenv("PARCEL_BROWSER_CHANNEL") or None
            )
            page = browser.new_page(viewport={"width": 1370, "height": 960})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url)
            page.get_by_role("button", name="运行调查").click()
            expect(page.get_by_role("heading", name="交接后未揽收")).to_be_visible()
            page.get_by_text("假设回放：什么证据会改变结论？").click()
            page.get_by_role("button", name="对比结论").click()
            expect(page.locator("output")).to_contain_text("交接后未揽收 → 正常履约")
            page.get_by_placeholder("姓名或值班代号").fill("测试值班员")
            page.get_by_role("textbox", name="审批意见").fill("已核查交接清单")
            page.get_by_role("button", name="批准并生成工单").click()
            expect(page.get_by_text("本地工单 WO-PT-61021")).to_be_visible()
            page.reload()
            expect(page.get_by_text("本地工单 WO-PT-61021")).to_be_visible()
            dest = ROOT / "output" / "playwright"
            dest.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(dest / "desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("searchbox").fill("江宁")
            expect(page.locator("#list button")).to_have_count(1)
            page.locator("#list button").click()
            page.get_by_role("button", name="运行调查").click()
            expect(page.get_by_role("heading", name="证据不足")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            page.screenshot(path=str(dest / "mobile.png"), full_page=True)
            browser.close()
        print(
            "Browser flow passed: triage, replay, approval, persistence, mobile search, insufficient evidence."
        )
    finally:
        srv.terminate()
        srv.wait(timeout=10)
