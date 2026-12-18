"""Local acceptance test. Start in repository root after frontend and Python setup."""

import os
import sqlite3
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf8")
root = Path.cwd()
py = str(
    root
    / (
        "backend/.venv/Scripts/python.exe"
        if os.name == "nt"
        else "backend/.venv/bin/python"
    )
)
url = "http://localhost:15173"
env = dict(
    os.environ,
    CANTEEN_API="http://127.0.0.1:18117",
    APP_ENV="development",
    FRONTEND_ORIGIN=url,
    ALLOWED_STUDENT_EMAIL_DOMAINS="",
    GOOGLE_CLIENT_ID="",
    UPI_PAYEE_ADDRESS="test@invalid",
    UPI_PAYEE_NAME="Test only",
)


def button(p, name):
    p.get_by_role("button", name=name, exact=True).first.click()


def page(p, name):
    p.locator("nav a").filter(has_text=name).click()


def see(p, text):
    p.get_by_text(text, exact=False).first.wait_for()


def fits(p):
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")


def checkout(s):
    page(s, "Menu")
    button(s, "Add Coffee")
    page(s, "Cart")
    button(s, "Submit order")
    see(s, "Waiting for canteen approval")


def exercise(b):
    errors = []

    def session(role, width):
        p = b.new_page(viewport=dict(width=width, height=860))
        p.set_default_timeout(5500)
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda d: d.accept())
        p.on(
            "response",
            lambda r: (
                print(r.status, r.url)
                if r.status >= 400 and "/auth/me" not in r.url
                else None
            ),
        )
        p.goto(url)
        if role == "new":
            button(p, "New student? Create an account")
            p.get_by_label("Full name").fill("Kai Student")
        p.get_by_label("Email").fill(role + "@example.com")
        p.get_by_label("Password", exact=True).fill("prototype-password")
        button(p, "Create student account" if role == "new" else "Sign in")
        see(p, "Live")
        fits(p)
        return p

    s = session("new", 320)
    a = session("admin", 1180)
    try:
        page(a, "Incoming")
        checkout(s)
        fits(s)
        see(a, "Kai Student")
        s.reload()
        see(s, "Waiting for canteen approval")
        button(a, "Approve")
        see(s, "Submit payment reference")
        s.wait_for_function(
            "document.querySelector('.upi-panel img')?.naturalWidth > 0"
        )
        s.locator("form input").fill("000000000001")
        button(s, "Submit payment reference")
        see(s, "Awaiting payment verification")
        button(a, "Credit not found")
        see(s, "Staff could not match")
        s.locator("form input").fill("000000000002")
        button(s, "Submit payment reference")
        see(a, "UTR 000000000002")
        button(a, "Confirm bank credit")
        see(s, "C001")
        see(s, "Orders ahead")
        print("approval, payment retry, token and queue passed")
        page(a, "Kitchen")
        button(a, "Start preparing")
        see(s, "Preparing your food")
        button(a, "Mark ready")
        see(s, "Ready for collection")
        page(a, "Pickup")
        a.get_by_placeholder("C001").fill("C001")
        button(a, "Verify token")
        button(a, "Confirm collection")
        see(s, "View outcome")
        button(s, "Order history")
        s.locator("article .COLLECTED").wait_for()
        print("kitchen, collection, automatic updates passed")
        page(a, "Incoming")
        checkout(s)
        button(a, "Reject")
        a.get_by_label("Reason shown to student").fill("Sold out")
        button(a, "Confirm rejection")
        see(s, "View outcome")
        button(s, "Order history")
        see(s, "Sold out")
        checkout(s)
        button(s, "Cancel order")
        see(s, "View outcome")
        page(a, "Reports")
        see(a, "3 orders submitted")
        fits(a)
        page(a, "Menu")
        button(a, "Add dish")
        a.get_by_label("Dish name").fill("Soup")
        a.get_by_label("Category", exact=True).fill("Lunch")
        a.get_by_label("Price (₹)").fill("55")
        button(a, "Save dish")
        page(s, "Menu")
        s.get_by_role("heading", name="Soup").wait_for()
        for width in [320, 390, 768, 1440]:
            s.set_viewport_size(dict(width=width, height=860))
            fits(s)
        page(a, "Incoming")
        for i in range(2):
            page(s, "Menu")
            button(s, "Add Coffee")
            page(s, "Cart")
            s.locator("main select").select_option("COUNTER")
            button(s, "Submit order")
            see(s, "Waiting for canteen approval")
            button(a, "Approve")
            see(s, "C00" + str(i + 2))
        see(s, "Orders ahead")
        assert s.locator(".metrics b").first.inner_text() == "#2"
        page(a, "Kitchen")
        button(a, "Start preparing")
        button(a, "Mark ready")
        s.wait_for_function("document.querySelector('.metrics b')?.innerText==='#1'")
        page(a, "Pickup")
        a.get_by_placeholder("C001").fill("C002")
        button(a, "Verify token")
        button(a, "Confirm counter payment")
        button(a, "Confirm collection")
        page(s, "My orders")
        see(s, "C003")
        s.context.set_offline(True)
        s.wait_for_timeout(1100)
        page(a, "Kitchen")
        button(a, "Start preparing")
        s.context.set_offline(False)
        see(s, "Live")
        see(s, "Preparing your food")
        button(a, "Mark ready")
        see(s, "Ready for collection")
        print("counter payment, two orders, FIFO movement and resync passed")
        page(a, "Requests")
        page(s, "Rewards")
        button(s, "Earn rewards")
        s.get_by_label("Activity title").fill("Library volunteer")
        s.get_by_label("Activity date").fill("2024-01-01")
        s.get_by_label("Description").fill("Helped organize books")
        s.locator("input[type=file]").set_input_files(d + "/test.pdf")
        fits(s)
        button(s, "Submit for verification")
        see(a, "Library volunteer")
        with a.expect_download() as proof:
            a.get_by_text("test.pdf", exact=False).click()
        assert proof.value.path().read_bytes().startswith(b"%PDF")
        a.locator("input[name=amount]").fill("50")
        button(a, "Save decision")
        see(s, "50 credited")
        button(s, "Wallet")
        see(s, "50 available")
        fits(s)
        page(a, "Incoming")
        page(s, "Menu")
        button(s, "Add Coffee")
        for _ in range(5):
            button(s, "Increase Coffee")
        page(s, "Cart")
        button(s, "Apply ₹50")
        see(s, "₹70")
        button(s, "Submit order")
        see(s, "Waiting for canteen approval")
        button(a, "Approve")
        see(s, "Pay ₹70 by UPI")
        s.locator("form input").fill("000000000003")
        button(s, "Submit payment reference")
        see(a, "UTR 000000000003")
        button(a, "Confirm bank credit")
        see(s, "C004")
        page(a, "Kitchen")
        button(a, "Start preparing")
        button(a, "Mark ready")
        see(s, "Ready for collection")
        page(a, "Pickup")
        a.get_by_placeholder("C001").fill("C004")
        button(a, "Verify token")
        button(a, "Confirm collection")
        button(s, "Rate your order")
        s.get_by_label("Overall 1 stars").check()
        s.get_by_label("Coffee 4 stars").check()
        button(s, "Save feedback")
        see(s, "Edit feedback")
        page(s, "Rewards")
        see(s, "0.3 available")
        page(s, "Menu")
        see(s, "4.0 ★ (1 verified)")
        page(a, "Feedback")
        see(a, "4.00 ★ (1)")
        page(a, "Credits")
        see(a, "0.3 available")
        print(
            "private PDF, award, discounted UPI, collection, feedback and ratings passed"
        )
        page(a, "Settings")
        a.locator("input[name=horizon_days]").fill("1")
        a.locator("input[name=scheduled_counter]").check()
        button(a, "Save rewards and pickup")
        see(a, "Rewards and pickup saved")
        page(a, "Incoming")
        button(s, "Add Coffee")
        page(s, "Cart")
        button(s, "Schedule pickup")
        slot = s.get_by_label("Pickup time", exact=False)
        slot.locator("option").nth(3).wait_for(state="attached")
        slot.select_option(index=3)
        see(s, "Kitchen release planned")
        s.get_by_label("Payment after approval").select_option("COUNTER")
        fits(s)
        button(s, "Submit order")
        see(s, "Waiting for canteen approval")
        button(a, "Approve")
        see(s, "Scheduled and confirmed")
        assert not s.locator(".metrics").count()
        page(a, "Scheduled")
        see(a, "Release early")
        fits(a)
        button(a, "Release early")
        see(s, "Orders ahead")
        button(s, "Cancel order")
        see(s, "View outcome")
        page(a, "Reports")
        see(a, "7 orders submitted")
        see(a, "Reward activity")
        print(
            "scheduled booking, staff settings, early release, cancellation and reports passed"
        )
        page(s, "Profile")
        button(s, "Log out")
        see(s, "Welcome back")
        print(
            "rejection, cancellation, reports, menu sync, responsive widths, logout passed"
        )
        assert not errors, errors
    except Exception:
        for p in [s, a]:
            print(p.locator("body").inner_text()[:450])
        raise


with tempfile.TemporaryDirectory() as d:
    db = d + "/check.db"
    env["DOCUMENT_STORAGE_PATH"] = d + "/private"
    env["PAYMENT_MODE"] = "manual"
    sp.run(
        [
            py,
            "-c",
            "from pypdf import PdfWriter; import sys; p=PdfWriter();p.add_blank_page(width=300,height=400);p.write(sys.argv[1])",
            d + "/test.pdf",
        ],
        check=True,
    )
    env["DATABASE_URL"] = "sqlite:///" + db.replace(chr(92), "/")
    for args in [("alembic", "upgrade", "head"), ("app.seed",)]:
        sp.run([py, "-m", *args], cwd="backend", env=env, check=True)
    api = sp.Popen(
        [py, "-m", "uvicorn", "app.main:app", "--port", "18117"],
        cwd="backend",
        env=env,
        stdout=sp.DEVNULL,
        stderr=sp.DEVNULL,
    )
    ui = sp.Popen(
        ["node", "node_modules/vite/bin/vite.js", "--port", "15173", "--strictPort"],
        cwd="frontend",
        env=env,
        stdout=sp.DEVNULL,
    )
    try:
        time.sleep(2)
        with sync_playwright() as w:
            b = w.chromium.launch(channel="msedge", headless=True)
            exercise(b)
            b.close()
        con = sqlite3.connect(db)
        assert con.execute("pragma integrity_check").fetchone() == ("ok",)
        assert not con.execute("pragma foreign_key_check").fetchall()
        assert con.execute("select status from orders order by id").fetchall() == [
            ("COLLECTED",),
            ("REJECTED",),
            ("CANCELLED",),
            ("COLLECTED",),
            ("READY",),
            ("COLLECTED",),
            ("CANCELLED",),
        ]
        assert con.execute(
            "select status from digital_tokens where order_id=1"
        ).fetchone() == ("REDEEMED",)
        con.close()
        print("database passed")
    finally:
        for proc in [ui, api]:
            if proc.poll() is None:
                if os.name == "nt":
                    sp.run(
                        ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                        stdout=sp.DEVNULL,
                    )
                else:
                    proc.terminate()
            proc.wait()
        time.sleep(1)
