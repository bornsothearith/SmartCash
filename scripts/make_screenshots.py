"""SCG-73: real app screenshots + docs/SmartCash_App_Screenshots.pdf for the LMS.

Safe by design: the app runs from a temporary folder WITHOUT .streamlit/secrets.toml and with
config.database_url() forced to None, on a throwaway SQLite file filled with demo data.
It never connects to Neon.

Needs (not in requirements.txt, only for this script):
    pip install playwright        # uses the Google Chrome already installed (channel="chrome")
Run:
    python scripts/make_screenshots.py
"""
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import date, timedelta
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "screenshots"
PDF = ROOT / "docs" / "SmartCash_App_Screenshots.pdf"
PORT = 8597
URL = f"http://localhost:{PORT}/"
WIDTH = 1440
MAX_HEIGHT = 2000          # very long pages are cut here so they stay readable in the PDF

LAUNCHER = '''"""Screenshot launcher: throwaway SQLite next to this file, never Neon."""
import runpy, sys
from pathlib import Path
sys.path.insert(0, {root!r})
from smartcash import config
config.DB_PATH = Path(__file__).with_name("screens.db")
config.database_url = lambda: None
runpy.run_path({app!r}, run_name="__main__")
'''

SHOTS = [  # (file, caption)
    ("01_log_in.png", "Log in: username and password; each user sees only their own data."),
    ("02_sign_up.png", "Sign up: a nickname and a password, no real name, email or phone needed."),
    ("03_first_time_setup.png", "First-time setup (step 1 of 3): main currency, skippable."),
    ("04_dashboard.png", "Dashboard (Overview): income, spending, net cash flow, savings rate and charts."),
    ("05_weekly_monthly_summary.png", "Monthly view of the Overview with the weekly totals table opened."),
    ("06_add_transaction_mixed_payment.png",
     "Add transaction: USD or KHR with the NBC rate; here paid $2.00 and got 2,000 KHR change."),
    ("07_transactions_edit_delete.png", "Transactions list (filtered) with Edit and Delete for each row."),
    ("08_budgets_alert.png", "Budgets (Premium): alerts when a budget passes 80% and 100%."),
    ("09_recurring.png", "Recurring transactions: Repeat every week or month; the list shows each rule with Stop."),
    ("10_plans.png", "Plans page: what Free and Premium include (demo switch, no real payments)."),
    ("11_premium_forecast_range.png", "Premium: next-week forecast with its likely range and accuracy."),
    ("12_premium_savings_goals.png", "Premium: savings goal with progress and a feasibility estimate."),
    ("13_premium_monthly_report.png", "Premium: monthly report with KPIs, categories, budgets and PDF/CSV download."),
    ("14_leave_and_delete.png", "Leave the study and delete my data: download a CSV, confirm, then delete everything."),
]


# ---------------- data (throwaway SQLite only) ----------------
def seed(db_path):
    sys.path.insert(0, str(ROOT))
    from smartcash import config
    config.database_url = lambda: None
    config.DB_PATH = db_path
    from smartcash import auth, budgets, db, goals, recurring, user_settings
    from smartcash import transactions as tx

    conn = db.connect()
    pw = secrets.token_urlsafe(12)
    demo = auth.create_user(conn, "demo_student", pw, pw)
    user_settings.skip(conn, demo)
    tx.reset_demo_data(conn, demo)
    goals.create_goal(conn, demo, "New laptop", 300, date.today() + timedelta(days=180), saved_usd=50)
    start = (date.today().replace(day=1) - timedelta(days=40)).replace(day=1)
    recurring.add_rule(conn, demo, recurring.Rule(
        tx.Transaction(start, "expense", 5, "USD", "Phone & internet", "Mobile banking / QR",
                       "Demo: phone plan"), "monthly"))
    recurring.add_rule(conn, demo, recurring.Rule(
        tx.Transaction(date.today() - timedelta(days=14), "income", 20, "USD", "Allowance",
                       "Cash", "Demo: weekly allowance"), "weekly"))
    recurring.run_due(conn, demo)
    # Budgets from what this month really holds (after the recurring entries), so alerts show:
    # the biggest category goes over 100%, the next one is at about 90% (the 80% warning).
    month = budgets.month_key(date.today())
    spent = sorted(budgets.spent_by_category(conn, demo, month).items(), key=lambda kv: -kv[1])
    for (category, usd), share in zip(spent[:2], (0.8, 1.1)):
        budgets.save_budget(conn, demo, month, category, max(1, round(usd * share)),
                            max_budgets=None)
    auth.create_user(conn, "new_student", pw, pw)          # never finished setup
    conn.close()
    return pw


# ---------------- app ----------------
def start_app(work):
    (work / ".streamlit").mkdir()
    shutil.copy(ROOT / ".streamlit" / "config.toml", work / ".streamlit" / "config.toml")  # theme only
    (work / "launch.py").write_text(LAUNCHER.format(root=str(ROOT), app=str(ROOT / "app.py")),
                                    encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "launch.py",
                             "--server.port", str(PORT), "--server.headless", "true",
                             "--browser.gatherUsageStats", "false"],
                            cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(URL + "_stcore/health", timeout=2)
            return proc
        except OSError:
            time.sleep(1)
    proc.kill()
    raise RuntimeError("the app did not start")


# ---------------- browser helpers ----------------
def settle(page, ms=2500):
    page.wait_for_timeout(ms)
    page.wait_for_selector('[data-testid="stStatusWidget"]', state="detached", timeout=30000)
    page.wait_for_timeout(500)


def shot(page, name):
    """Full-width screenshot of the whole page (Streamlit scrolls inside stMain)."""
    height = page.evaluate("""() => {
        const m = document.querySelector('[data-testid="stMain"]') || document.body;
        return Math.max(m.scrollHeight, window.innerHeight); }""")
    page.set_viewport_size({"width": WIDTH, "height": min(int(height) + 20, MAX_HEIGHT)})
    settle(page, 1200)
    page.screenshot(path=str(OUT_DIR / name))
    page.set_viewport_size({"width": WIDTH, "height": 900})
    print("saved", name)


def login(page, user, pw):
    page.goto(URL)
    page.wait_for_selector("text=Welcome to SmartCash", timeout=60000)
    page.get_by_label("Username").first.fill(user)
    page.get_by_label("Password", exact=True).first.fill(pw)
    page.get_by_role("button", name="Log in").click()
    settle(page)


def menu(page, name):
    page.get_by_test_id("stSidebar").get_by_text(name, exact=True).click()
    settle(page)


def radio(page, group, option):
    page.locator('[data-testid="stRadio"]').filter(has_text=group).get_by_text(
        option, exact=True).click()
    settle(page, 1200)


def take_all(pw):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": WIDTH, "height": 900})
        page = ctx.new_page()

        page.goto(URL)
        page.wait_for_selector("text=Welcome to SmartCash", timeout=60000)
        settle(page)
        shot(page, SHOTS[0][0])
        page.get_by_role("tab", name="Sign up").click()
        page.wait_for_timeout(800)
        shot(page, SHOTS[1][0])

        login(page, "new_student", pw)
        page.wait_for_selector("text=Quick setup", timeout=30000)
        shot(page, SHOTS[2][0])
        ctx.close()

        ctx = browser.new_context(viewport={"width": WIDTH, "height": 900})
        page = ctx.new_page()
        login(page, "demo_student", pw)

        menu(page, "Overview")
        shot(page, SHOTS[3][0])
        last_month = (date.today().replace(day=1) - timedelta(days=1)).strftime("%B %Y")
        page.get_by_label("Period").click()
        page.get_by_role("option", name=last_month).click()
        settle(page)
        page.get_by_text("Show data").first.click()
        settle(page, 1000)
        shot(page, SHOTS[4][0])

        menu(page, "Add transaction")
        radio(page, "Currency", "USD")
        radio(page, "Change received in", "KHR")
        page.get_by_label("Amount (USD)").fill("2")
        page.get_by_label("Change received (KHR, optional)").fill("2000")
        page.get_by_label("Note (optional)").fill("Demo: coffee, paid $2, change in riel")
        page.get_by_role("heading", name="Add transaction").first.click()   # leave the field
        settle(page, 1000)
        shot(page, SHOTS[5][0])

        menu(page, "Transactions")
        box = page.locator('[data-testid="stMultiSelect"]').filter(has_text="Category")
        box.locator("input").click()
        page.keyboard.type("Phone")
        page.keyboard.press("Enter")
        page.keyboard.press("Escape")
        page.get_by_role("heading", name="Transactions").first.click()
        settle(page)
        shot(page, SHOTS[6][0])

        menu(page, "Add transaction")
        radio(page, "Change received in", "USD")
        page.get_by_label("Amount (USD)").fill("5")
        page.get_by_label("Note (optional)").fill("Demo: monthly meal plan")
        page.set_viewport_size({"width": WIDTH, "height": 1400})          # Repeat in view
        page.locator('[data-testid="stSelectbox"]').nth(2).click()        # Category, Paid with, Repeat
        page.get_by_role("option", name="Every month").click()
        page.get_by_role("heading", name="Add transaction").first.click()   # leave the field
        settle(page, 1000)
        shot(page, SHOTS[8][0])

        menu(page, "Plans")
        shot(page, SHOTS[9][0])

        page.get_by_text("Premium plan (demo)", exact=True).click()   # demo switch on
        settle(page)
        menu(page, "Budgets")
        shot(page, SHOTS[7][0])
        menu(page, "Forecast")
        shot(page, SHOTS[10][0])
        menu(page, "Goals")
        shot(page, SHOTS[11][0])
        menu(page, "Reports")
        shot(page, SHOTS[12][0])

        menu(page, "Import diary")
        page.get_by_text("Leave the study and delete my data").first.click()
        settle(page, 1000)
        shot(page, SHOTS[13][0])
        browser.close()


# ---------------- PDF ----------------
def build_pdf():
    from playwright.sync_api import sync_playwright
    pages = [f"""
<section class="cover">
  <h1>SmartCash – App screenshots</h1>
  <p class="big">Group 11</p>
  <p>Live at <b>https://smartcash.streamlit.app</b></p>
  <p class="note">All data shown is <b>demo data</b> (fake, generated for the presentation).
  It is not real user data. Screens taken from the app on {date.today():%d %B %Y}.</p>
  <ol>{''.join(f'<li>{escape(c)}</li>' for _, c in SHOTS)}</ol>
</section>"""]
    for n, (name, caption) in enumerate(SHOTS, start=1):
        pages.append(f"""
<section class="shot"><p class="cap"><b>{n}.</b> {escape(caption)}</p>
<img src="{(OUT_DIR / name).as_uri()}"></section>""")
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
@page {{ size: A4 landscape; margin: 10mm; }}
body {{ font-family: "Segoe UI", Arial, sans-serif; color: #192B46; margin: 0; }}
section {{ page-break-after: always; height: 188mm; display: flex; flex-direction: column; }}
section:last-child {{ page-break-after: auto; }}
.cover {{ justify-content: center; padding: 0 20mm; }}
.cover h1 {{ font-size: 30pt; margin: 0 0 4mm; }}
.cover .big {{ font-size: 16pt; margin: 0 0 2mm; }}
.cover .note {{ background: #FFF4E5; border: 1px solid #F5C98B; border-radius: 6px;
  padding: 3mm 4mm; color: #7A4A00; }}
.cover ol {{ font-size: 10pt; columns: 2; color: #334962; }}
.cap {{ font-size: 12pt; margin: 0 0 3mm; }}
.shot img {{ max-width: 100%; max-height: 176mm; object-fit: contain; align-self: center;
  border: 1px solid #E3E8EE; }}
</style></head><body>{''.join(pages)}</body></html>"""
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index.html"
        index.write_text(html, encoding="utf-8")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            page.goto(index.as_uri())
            page.wait_for_load_state("load")
            page.pdf(path=str(PDF), format="A4", landscape=True, print_background=True)
            browser.close()
    print(f"Wrote {PDF.relative_to(ROOT)} ({PDF.stat().st_size // 1024} KB)")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        pw = seed(work / "screens.db")
        proc = start_app(work)
        try:
            take_all(pw)
        finally:
            proc.terminate()
            proc.wait(timeout=20)
    build_pdf()


if __name__ == "__main__":
    main()
