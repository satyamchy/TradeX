"""Optional smoke test using a local Chrome installation and Python Playwright.
Run with system Python from backend/ after building the frontend with same-origin URLs.
"""
import base64
import os
from pathlib import Path
import secrets
import socket
from subprocess import Popen
from tempfile import TemporaryDirectory
from time import sleep
from playwright.sync_api import sync_playwright


def run():
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        origin=f"http://127.0.0.1:{port}"
        password=secrets.token_hex(16)
        env=dict(os.environ,APP_ENV="test",COOKIE_SECURE="false",JWT_SECRET=secrets.token_hex(32),
            CREDENTIALS_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(),
            TRUSTED_HOSTS="127.0.0.1",TRUSTED_ORIGINS=origin,OWNER_USERNAME="uitester",
            OWNER_PASSWORD=password,OWNER_EMAIL="uitester@example.com",
            DATABASE_URL="sqlite:///"+(Path(folder)/"test.sqlite").as_posix())
        server=Popen([r".venv\Scripts\python.exe","-m","uvicorn","app.desk.main:app","--host","127.0.0.1",
                      "--port",str(port),"--log-level","warning"],env=env)
        try:
            for _ in range(80):
                with socket.socket() as sock:
                    if not sock.connect_ex(("127.0.0.1",port)):
                        break
                sleep(.25)
            browser=pw.chromium.launch(channel="chrome",headless=True)
            page=browser.new_page(viewport={"width":1366,"height":850})
            page.set_default_timeout(8000)
            errors=[]
            orders=[]
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(origin+"/") else route.abort())
            page.on("request",lambda req:orders.append(req.post_data) if req.url.endswith("/paper") else None)
            page.goto(origin)
            page.get_by_label("Username or email").fill("uitester")
            page.get_by_label("Password",exact=True).fill(password)
            page.get_by_text("Sign in",exact=True).click()
            page.get_by_text("● Streaming",exact=True).wait_for()
            if os.getenv("TRADEX_PREVIEW"):
                page.screenshot(path="desk-preview.png")
            server.terminate()
            server.wait()
            page.get_by_text("Reconnecting…",exact=True).wait_for()
            server=Popen([r".venv\Scripts\python.exe","-m","uvicorn","app.desk.main:app","--host","127.0.0.1",
                          "--port",str(port),"--log-level","warning"],env=env)
            page.get_by_text("● Streaming",exact=True).wait_for(timeout=25000)
            def link(name):
                page.get_by_role("link",name=name,exact=True).first.click()
            def button(name):
                page.get_by_role("button",name=name,exact=True).first.click()
            page.get_by_label("Find stock").fill("DEMO")
            page.get_by_label("Find stock").press("Enter")
            page.get_by_text("Historical OHLCV").wait_for()
            page.get_by_label("Timeframe").select_option("15")
            link("Signals")
            button("Evaluate signals")
            page.get_by_text("Historical signals",exact=False).wait_for()
            link("Strategies")
            link("Compare & select")
            button("Compare enabled strategies")
            page.get_by_text("Volume spike",exact=False).first.wait_for()
            assert "minutes=15" in page.url
            page.reload()
            page.get_by_text("Compare enabled strategies").wait_for()
            assert "minutes=15" in page.url
            for name in ("Portfolio","Orders & Funds","Activity","Settings","Dashboard"):
                link(name)
            page.set_viewport_size({"width":390,"height":844})
            link("Stock Workspace")
            page.get_by_text("Historical OHLCV").wait_for()
            if os.getenv("TRADEX_PREVIEW"):
                page.screenshot(path="phone-preview.png")
            main=page.locator("main")
            before=page.locator("header").bounding_box()
            main.evaluate("(node)=>node.scrollTop=400")
            assert main.evaluate("(node)=>node.scrollTop")>0
            assert page.locator("header").bounding_box()==before
            assert page.evaluate("document.body.scrollWidth<=innerWidth")
            link("Trading")
            link("Automation")
            page.get_by_label("Require approval before each entry").uncheck()
            assert page.get_by_role("button",name="Start automation").is_disabled()
            button("Discard changes")
            link("Manual")
            button("BUY")
            assert not orders
            button("Confirm paper order")
            page.get_by_text("Exit paper position").wait_for()
            assert len(orders)==1
            button("View Journey")
            page.get_by_text("FILLED",exact=False).first.wait_for()
            for tab in ("Activity","Agents","Outcomes","AI feedback","Settings","AI providers","Notifications","Portfolio","Exit approvals"):
                link(tab)
            assert not errors,errors
            print("PASS desktop and mobile workspace, stream, research, navigation, paper review, journey")
            browser.close()
        finally:
            server.terminate()
            server.wait()


if __name__=="__main__":
    run()
