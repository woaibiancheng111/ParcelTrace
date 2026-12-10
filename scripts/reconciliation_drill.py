"""Real two-process crash/recovery drill with a reused disk database and HTTP archive."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from contextlib import ExitStack
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http(url, body=None):
    req = Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=35) as response:
        return json.load(response)


def service(stack, app, port, env, probe):
    p = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            app,
            "--port",
            str(port),
            "--log-level",
            "error",
        ],
        cwd=ROOT,
        env=env,
    )

    def stop():
        if p.poll() is None:
            p.kill()
            p.wait(8)

    stack.callback(stop)
    for _ in range(150):
        if p.poll() is not None:
            raise RuntimeError("process exited: " + app)
        try:
            http(f"http://127.0.0.1:{port}" + probe)
            return p
        except OSError:
            time.sleep(0.08)
    raise RuntimeError("startup timeout: " + app)


def drill(browser=False):
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        cp = free_port()
        dp = free_port()
        while dp == cp:
            dp = free_port()
        base = f"http://127.0.0.1:{dp}"
        archive = f"http://127.0.0.1:{cp}"
        env = dict(
            os.environ,
            PARCEL_DB=str(Path(tmp) / "drill.sqlite"),
            PARCEL_ARCHIVE_URL=archive,
            PARCEL_MODEL_URL="",
        )
        carrier = service(stack, "parcel.carrier:app", cp, env, "/offer")
        desk = service(stack, "parcel.api:app", dp, env, "/health")
        s = http(base + "/api/reconcile", {"mode": "corrupt_once"})
        url = base + "/api/reconcile/" + s["id"]

        def step(old):
            return http(url + "/step?version=" + str(old["version"]), {})

        bad = step(s)
        assert bad["received"] == s["received"] and "摘要" in bad["history"][-1]["note"]
        saved = step(bad)
        assert len(saved["received"]) == 9
        desk.kill()
        desk.wait(8)
        service(stack, "parcel.api:app", dp, env, "/health")
        assert http(url) == saved
        carrier.kill()
        carrier.wait(8)
        blocked = step(saved)
        assert (
            blocked["received"] == saved["received"]
            and blocked["history"][-1]["outcome"] == "blocked"
        )
        assert http(url + "/ask", {"intent": "no_carrier_scan"})["abstained"]
        service(stack, "parcel.carrier:app", cp, env, "/offer")
        # Simulator restarts re-arm one-shot faults. Fail closed and retry once.
        st = blocked
        for _ in range(4):
            st = step(st)
            if st["published"]:
                break
        assert st["published"] and len(st["received"]) == 12
        rs = [
            http(base + "/api/cases/" + p["case_id"] + "/run", {})["report"]["code"]
            for p in st["cases"]
        ]
        assert rs == ["on_track", "pickup_gap", "on_track"]
        assert step(st) == st
        if browser:
            from playwright.sync_api import sync_playwright, expect

            with sync_playwright() as pw:
                b = pw.chromium.launch(
                    channel=os.getenv("PARCEL_BROWSER_CHANNEL") or None
                )
                page = b.new_page(viewport=dict(width=1280, height=960))
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base + "/lab.html")
                page.get_by_role("button", name="接收新批次").click()
                expect(page.get_by_text("7 / 12", exact=True)).to_be_visible()
                page.get_by_role("button", name="哪些运单仍未揽收").click()
                expect(page.locator("#answer")).to_contain_text("暂不能")
                advance = page.get_by_role("button", name="连续补取至完成或出错")
                advance.click()
                expect(page.locator("#status")).to_contain_text("摘要不匹配")
                advance.click()
                expect(page.get_by_text("完整 · 已发布")).to_be_visible()
                page.get_by_role("button", name="哪些运单仍未揽收").click()
                expect(page.locator("#answer")).to_contain_text("HZ102")
                dest = ROOT / "output" / "playwright"
                dest.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(dest / "reconcile.png"), full_page=True)
                page.get_by_role("link", name="调查运单").nth(1).click()
                page.get_by_role("button", name="运行调查").click()
                expect(page.get_by_role("heading", name="交接后未揽收")).to_be_visible()
                assert not errors, errors
                b.close()
        return dict(
            initial_verified=len(s["received"]),
            after_corruption=len(bad["received"]),
            after_restart=len(saved["received"]),
            after_disconnect=len(blocked["received"]),
            published_cases=len(st["cases"]),
            reports=rs,
            range_reads=[
                [e["lo"], e["hi"]] for e in st["history"] if e["outcome"] == "recover"
            ],
            browser=browser,
        )


if __name__ == "__main__":
    print(json.dumps(drill("--browser" in sys.argv), indent=2))
