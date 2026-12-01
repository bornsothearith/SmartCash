"""SmartCash app. Run with:  streamlit run app.py

SCG-75 Log in / sign up        -> each user only sees their own data
SCG-31 Add expense, SCG-33 View and filter
SCG-53 Overview filters, SCG-54 Study insights, SCG-56 Monthly budgets
SCG-62 Forecast accuracy, SCG-64 Free/Premium demo switch
SCG-28 Daily USD/KHR rate
Look: docs/design/smartcash-ui-design.pdf
"""
import os
from datetime import date, timedelta

import pandas as pd
import streamlit as st

# Must run BEFORE the other smartcash imports: after a git push, reload any
# smartcash file that changed, so new app.py never runs with old module code.
from smartcash import freshness
freshness.reload_if_changed()

from smartcash import analytics, auth, budgets, config, consent, db, goals, outliers, plans, rates, reports
from smartcash import study_insights as study
from smartcash import statistical_tests as stats_test
from smartcash import diary_import
from smartcash import transactions as tx
from smartcash import transfers as trf
from smartcash import user_settings
from smartcash import my_data
from smartcash import recurring
from smartcash.ui import charts, theme

st.set_page_config(page_title="SmartCash", page_icon="💵", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown(theme.CSS, unsafe_allow_html=True)

def get_connection():
    """PostgreSQL: one connection per browser session, reused on every click
    (opening a new one each time would leak connections on the free plan).
    SQLite (local/tests): a new connection each run, because SQLite connections
    can't move between Streamlit's threads."""
    if not config.database_url():
        return db.connect()
    conn = st.session_state.get("_db_conn")
    if conn is None or conn.closed:
        conn = st.session_state["_db_conn"] = db.connect()
    return conn


conn = get_connection()

# Study Insights (SCG-54) is HIDDEN for now: there are no real study participants yet,
# and demo/synthetic data is never used for findings (SCG-29). The code is kept; see
# docs/HANDOFF.md. Set the environment variable SMARTCASH_SHOW_STUDY_INSIGHTS=1 to show it.
SHOW_STUDY_INSIGHTS = os.environ.get("SMARTCASH_SHOW_STUDY_INSIGHTS") == "1"
PAGES = (["Overview", "Transactions", "Budgets", "Goals", "Reports", "Forecast"]
         + (["Study Insights"] if SHOW_STUDY_INSIGHTS else [])
         + ["Add transaction", "Import diary", "Plans"])
st.session_state.setdefault("page", "Transactions")


def go_to_add():
    st.session_state.page = "Add transaction"


# ---------------- SCG-64: Free / Premium demo switch ----------------
def current_plan():
    """The plan picked with the sidebar demo toggle. Free until switched; no payments."""
    return plans.PREMIUM if st.session_state.get("premium_demo") else plans.FREE


def show_lock(feature):
    """Tell a Free user that this feature is Premium and how to try it."""
    st.markdown(f"<div class='sc-lock'>🔒 <b>{theme.escape(feature)}</b> is a Premium feature. "
                "Turn on <i>Premium plan (demo)</i> in the sidebar to try it. "
                "No payment needed.</div>", unsafe_allow_html=True)


# ---------------- SCG-66: Premium overspending alerts ----------------
def month_alerts(user_id, month):
    """Budgets this month that reached 80% or 100% (any plan; pages decide whether to show)."""
    saved = budgets.list_budgets(conn, user_id, month)
    if not saved:
        return []
    return budgets.alerts(budgets.spent_by_category(conn, user_id, month), saved, month)


def show_budget_alerts(found):
    for alert in found:
        text = (f"**{alert['category']} budget: {alert['level']}% reached.** "
                f"{alert['reason']}").replace("$", "\\$")
        if alert["level"] == 100:
            st.error(text, icon="🚨")
        else:
            st.warning(text, icon="⚠️")


# Page changes must happen in callbacks (they run BEFORE the menu is drawn).
# Setting st.session_state.page after the menu exists crashes Streamlit.
def start_edit(tx_id):
    st.session_state.edit_id = tx_id
    st.session_state.pop("delete_id", None)


def stop_edit():
    st.session_state.pop("edit_id", None)


def ask_delete(tx_id):
    st.session_state.delete_id = tx_id


def cancel_delete():
    st.session_state.pop("delete_id", None)


def confirm_delete(tx_id, label):
    # Only remember the choice here. The delete itself runs in the page code below,
    # because a callback must not use the database connection from the previous run
    # (SQLite only allows a connection in the thread that made it).
    st.session_state.pop("delete_id", None)
    st.session_state.do_delete = (tx_id, label)


def run_pending_delete(user_id):
    pending = st.session_state.pop("do_delete", None)
    if pending:
        tx_id, label = pending
        try:
            tx.delete_transaction(conn, user_id, tx_id)
            st.session_state.flash = f"Deleted {label}."
        except ValueError:
            # Already gone: e.g. "Yes, delete" was clicked twice while the page was saving.
            # The goal (row deleted) is met, so say so calmly instead of crashing.
            st.session_state.flash = "That transaction was already deleted."


def ask_delete_transfer(transfer_id):
    st.session_state.do_delete_transfer = transfer_id


def run_pending_transfer_delete(user_id):
    transfer_id = st.session_state.pop("do_delete_transfer", None)
    if transfer_id:
        try:
            trf.delete_transfer(conn, user_id, transfer_id)
            st.session_state.flash = "Deleted the transfer."
        except ValueError:
            st.session_state.flash = "That transfer was already deleted."


def on_menu_change():
    # Picking a page in the menu always leaves the edit screen and any open delete question.
    st.session_state.pop("edit_id", None)
    st.session_state.pop("delete_id", None)


def show_flash():
    msg = st.session_state.pop("flash", None)
    if msg:
        st.success(msg.replace("$", "\\$"))


def log_out():
    # Forget everything about this session (user, filters, form values).
    old = st.session_state.get("_db_conn")
    if old is not None and not old.closed:
        old.close()
    for key in list(st.session_state.keys()):
        del st.session_state[key]


# ---------------- SCG-75: Log in / Sign up ----------------
def auth_page():
    with st.sidebar:
        st.markdown(theme.BRAND, unsafe_allow_html=True)
        st.markdown(theme.PRIVACY, unsafe_allow_html=True)

    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        goodbye = st.session_state.pop("goodbye", None)
        if goodbye:
            st.success(f"All your data and your account were deleted. Your deletion reference "
                       f"is **{goodbye}** (it is not linked to your name). Thank you for taking part.")
        st.title("Welcome to SmartCash")
        st.caption("Log in to see your own spending. Nobody else can see it.")
        login_tab, signup_tab = st.tabs(["Log in", "Sign up"])

        with login_tab:
            with st.form("login", clear_on_submit=True):
                username = st.text_input("Username", autocomplete="username")
                password = st.text_input("Password", type="password",
                                         autocomplete="current-password")
                sent = st.form_submit_button("Log in", type="primary",
                                             width="stretch")
            if sent:
                try:
                    st.session_state.user = auth.login(conn, username, password)
                    st.rerun()
                except auth.LoginError as e:
                    st.error(str(e))

        with signup_tab:
            st.markdown(
                "<div class='sc-note'><b>Privacy</b>Pick a nickname, not your real "
                "name. We never ask for your email, phone or bank details.</div>",
                unsafe_allow_html=True)
            with st.form("signup", clear_on_submit=True):
                new_user = st.text_input("Username", autocomplete="username",
                                         help="3–30 letters, numbers, _ or .")
                new_pw = st.text_input("Password", type="password",
                                       autocomplete="new-password",
                                       help="At least 8 characters, with a letter and a number.")
                confirm = st.text_input("Type the password again", type="password",
                                        autocomplete="new-password")
                made = st.form_submit_button("Create account", type="primary",
                                             width="stretch")
            if made:
                try:
                    uid = auth.create_user(conn, new_user, new_pw, confirm)
                    st.session_state.user = {"id": uid, "username": new_user.strip()}
                    st.rerun()
                except auth.SignupError as e:
                    for problem in e.problems:
                        st.error(problem)


# ---------------- SCG-33: Transactions list ----------------
def transactions_page(user_id):
    h1, h2 = st.columns([4, 1], vertical_alignment="bottom")
    h1.title("Transactions")
    h1.caption("Review, filter, and manage income and expenses.")
    run_pending_delete(user_id)
    run_pending_transfer_delete(user_id)
    show_flash()
    h2.button("+ Add transaction", type="primary", on_click=go_to_add,
              width="stretch")

    with st.container(border=True):
        f1, f2, f3 = st.columns([2, 2, 1])
        default_start = date.today() - timedelta(days=30)
        period = f1.date_input("Dates", value=(default_start, date.today()))
        cats = f2.multiselect("Category", sorted(set(tx.EXPENSE_CATEGORIES + tx.INCOME_CATEGORIES)),
                              placeholder="All categories")
        types = f3.multiselect("Type", ["expense", "income", "transfer"], placeholder="All",
                               format_func=str.capitalize)

    start, end = (period if isinstance(period, tuple) and len(period) == 2
                  else (period[0] if isinstance(period, tuple) else period, None))
    money_types = [t for t in (types or []) if t != "transfer"]
    show_money = not types or bool(money_types)
    rows = (tx.filter_transactions(conn, user_id, start, end, cats, money_types or None)
            if show_money else [])
    # SCG-160: transfers are listed with their own label but never counted in totals.
    transfers = ([] if cats or (types and "transfer" not in types)
                 else trf.list_transfers(conn, user_id, start, end))

    if not rows and not transfers:
        st.info("No transactions match these filters. Add a transaction or import a diary.")
        return

    for r in rows:
        r["rate"] = (rates.rate_used(date.fromisoformat(r["tx_date"]))
                     if r["currency"] == "KHR" else None)
        r["usd"] = tx.spent_usd(r)          # paid - change received (SCG-157)
    df = pd.DataFrame(rows, columns=["tx_date", "tx_type", "amount", "currency", "change_amount",
                                     "change_currency", "usd", "category", "payment_method",
                                     "note"] if not rows else None)
    spend = df.loc[df.tx_type == "expense", "usd"].sum() if rows else 0.0
    income = df.loc[df.tx_type == "income", "usd"].sum() if rows else 0.0
    net = income - spend
    today_rate = rates.rate_used(date.today())

    st.markdown(theme.cards([
        ("Income", f"${income:,.2f}", "USD equivalent", theme.GREEN),
        ("Spending", f"${spend:,.2f}", "USD equivalent", theme.AMBER),
        ("Net", f"{'-' if net < 0 else ''}${abs(net):,.2f}", "income minus spending", theme.BLUE),
        ("Rate used today", f"{today_rate.khr_per_usd:,.0f}",
         "KHR = $1 · NBC" + (" (earlier day)" if today_rate.filled else ""), theme.TEAL),
    ]), unsafe_allow_html=True)
    shown_transfers = []
    for t in transfers:
        shown_transfers.append({
            **t, "tx_type": "transfer", "category": trf.label(t), "payment_method": "Transfer",
            "usd": tx.to_usd(t["amount"], t["currency"], t["tx_date"]),
            "rate": (rates.rate_used(date.fromisoformat(t["tx_date"]))
                     if t["currency"] == "KHR" else None)})
    note = (f" Plus {len(transfers)} transfer(s) between your own accounts: listed, "
            "but not counted as income or spending." if transfers else "")
    st.caption(f"{len(rows)} transactions in this view.{note}")

    listed = sorted(rows + shown_transfers, key=lambda r: (r["tx_date"], r["id"]), reverse=True)
    st.markdown(theme.tx_table(listed), unsafe_allow_html=True)
    st.divider()
    st.subheader("Manage transactions")
    for row in rows:
        label = (f"{row['tx_date']} · {row['tx_type'].capitalize()} · {row['category']} · "
                 f"{tx.amount_text(row)}")
        left, middle, edit, delete = st.columns([4, 2, 1, 1], vertical_alignment="center")
        left.write(f"{row['tx_date']} · {row['tx_type'].capitalize()} · {row['category']}")
        middle.write(tx.amount_text(row).replace("$", "\\$"))
        edit.button("Edit", key=f"edit-{row['id']}", on_click=start_edit, args=(row["id"],))
        delete.button("Delete", key=f"delete-{row['id']}", on_click=ask_delete, args=(row["id"],))
        if st.session_state.get("delete_id") == row["id"]:
            # Ask right under the row the user clicked, not at the bottom of the list.
            with st.container(border=True):
                st.warning(f"Delete {label}? This can't be undone.".replace("$", "\\$"))
                yes, no, _ = st.columns([1, 1, 4])
                yes.button("Yes, delete", type="primary", key=f"yes-{row['id']}",
                           on_click=confirm_delete, args=(row["id"], label))
                no.button("Cancel", key=f"no-{row['id']}", on_click=cancel_delete)

    if transfers:
        st.subheader("Transfers (not counted in totals)")
        for t in transfers:
            left, middle, delete = st.columns([4, 2, 2], vertical_alignment="center")
            left.write(f"{t['tx_date']} · ⇄ {trf.label(t)}")
            middle.write(theme.money(t["amount"], t["currency"]).replace("$", "\\$"))
            delete.button("Delete transfer", key=f"del-transfer-{t['id']}",
                          on_click=ask_delete_transfer, args=(t["id"],))

    st.caption("USD uses the National Bank of Cambodia official rate of each "
               "transaction's day. On days with no official rate (weekends, "
               "holidays) the last earlier rate is used and its date is shown.")
    if not rows:
        return

    export = df[["tx_date", "tx_type", "amount", "currency", "change_amount", "change_currency",
                 "usd", "category", "payment_method", "note"]].round({"usd": 2})
    st.download_button("Export CSV", export.to_csv(index=False).encode("utf-8"),
                       "smartcash_transactions.csv", "text/csv")


# ---------------- SCG-157: change received back ----------------
def change_currency_picker(tx_type, currency, key, saved=None):
    """Expenses only: which currency the change came back in (default: the other one).

    Outside the form so the change box below switches format straight away."""
    if tx_type != "expense":
        return ""
    default = saved or ("KHR" if currency == "USD" else "USD")
    return st.radio("Change received in", tx.CURRENCIES, key=key, horizontal=True,
                    index=tx.CURRENCIES.index(default),
                    help="Paid $2.00 and got 2,000 KHR back? Pick KHR here and enter 2000 "
                         "below. Leave the change at 0 if you got none.")


def change_input(change_currency, value):
    """The change amount box (expenses only); 0 means no change."""
    if not change_currency:
        return 0.0
    return st.number_input(
        f"Change received ({change_currency}, optional)", min_value=0.0, value=value,
        step=0.25 if change_currency == "USD" else 500.0,
        format="%.2f" if change_currency == "USD" else "%.0f")


# ---------------- SCG-31: Add transaction ----------------
def add_page(user_id):
    st.title("Add transaction")
    st.caption("Record it now. Understand it later.")

    with st.container(border=True):
        tx_type = st.radio("Transaction type", ["expense", "income", "transfer"],
                           format_func=str.capitalize, horizontal=True)
        if tx_type == "transfer":
            transfer_form(user_id)
            return
        prefs = user_settings.defaults(conn, user_id)      # SCG-158 saved defaults
        # Outside the form so the amount box and the rate update straight away.
        c1, c2 = st.columns(2)
        currency = c1.radio("Currency", tx.CURRENCIES, horizontal=True,
                            index=tx.CURRENCIES.index(prefs["currency"]))
        tx_date = c2.date_input("Date", value=date.today(), max_value=date.today())
        change_currency = change_currency_picker(tx_type, currency, "add-change-cur")
        rate = rates.rate_used(tx_date)
        if "KHR" in (currency, change_currency):
            st.markdown(f"<div class='sc-note'><b>Rate used</b>{theme.rate_text(rate)}"
                        " · National Bank of Cambodia</div>", unsafe_allow_html=True)

        with st.form("add_expense", clear_on_submit=True, border=False):
            c3, c4 = st.columns(2)
            amount = c3.number_input(
                f"Amount ({currency})", min_value=0.0,
                step=0.25 if currency == "USD" else 500.0,
                format="%.2f" if currency == "USD" else "%.0f",
            )
            category_options = (tx.INCOME_CATEGORIES if tx_type == "income"
                                else user_settings.ordered_categories(prefs["categories"]))
            category = c4.selectbox("Income source" if tx_type == "income" else "Category",
                                    category_options)
            c5, c6 = st.columns(2)
            payment = c5.selectbox("Received as" if tx_type == "income" else "Paid with",
                                   tx.PAYMENT_METHODS)
            note = c6.text_input("Note (optional)", max_chars=200,
                                 placeholder="e.g. lunch near campus")
            change = change_input(change_currency, 0.0)
            repeat = st.selectbox("Repeat", ["Does not repeat", "Every week", "Every month"],
                                  help="SmartCash adds the next ones for you automatically.")
            saved = st.form_submit_button("Save transaction", type="primary")

    if saved:
        transaction = tx.Transaction(tx_date, tx_type, amount, currency, category, payment, note,
                                     change, change_currency if change else "")
        problems = tx.validate_transaction(transaction)
        if problems:
            for p in problems:
                st.error(p)
        else:
            # SCG-66: compare budgets before and after, so Premium users hear about a crossing.
            watch = current_plan() == plans.PREMIUM and tx_type == "expense"
            alert_month = budgets.month_key(tx_date)
            before = month_alerts(user_id, alert_month) if watch else []
            if repeat == "Does not repeat":
                tx.add_transaction(conn, user_id, transaction)
            else:
                # SCG-79: the rule creates this first entry and every later one (no duplicates).
                frequency = "weekly" if repeat == "Every week" else "monthly"
                recurring.add_rule(conn, user_id, recurring.Rule(transaction, frequency))
                created = recurring.run_due(conn, user_id)
                st.info(f"Repeats {repeat.lower()}. {created} entr{'y' if created == 1 else 'ies'} "
                        "added up to today; the next ones are added automatically.")
            shown = theme.money(amount, currency)
            if change:
                shown = tx.amount_text({"amount": amount, "currency": currency,
                                        "change_amount": change, "change_currency": change_currency,
                                        "tx_date": tx_date})
            elif currency == "KHR":
                shown += f" (≈ ${tx.to_usd(amount, currency, tx_date):,.2f} at {theme.rate_text(rate)})"
            # "\$" so Streamlit doesn't read "$...$" as a maths formula
            st.success(f"Saved: {shown} on {category}.".replace("$", "\\$"))
            if watch:
                show_budget_alerts(budgets.new_alerts(before, month_alerts(user_id, alert_month)))
    recurring_section(user_id)


def setup_panel(user_id):
    """SCG-158: 3-step first-time setup for new users. Can be skipped at any step."""
    step = st.session_state.get("setup_step", 1)
    with st.container(border=True):
        st.subheader(f"Welcome! Quick setup · step {step} of 3")
        if step == 1:
            st.write("Which currency do you use most? New transactions will start with it.")
            choice = st.radio("Your main currency", tx.CURRENCIES, horizontal=True,
                              index=tx.CURRENCIES.index(st.session_state.get("setup_currency", "USD")),
                              key="setup-currency-pick")
        elif step == 2:
            st.write("Pick the spending categories you use most. They will be listed first.")
            choice = st.multiselect("Your favourite categories", tx.EXPENSE_CATEGORIES,
                                    default=st.session_state.get("setup_categories", []),
                                    key="setup-categories-pick")
        else:
            choice = None
            st.markdown(
                "**How SmartCash works (30 seconds):**\n"
                "1. **Add transaction**: record spending or income in USD or KHR. Riel is shown "
                "in USD with the official NBC rate of that day.\n"
                "2. **Transactions**: see, filter, edit or delete what you recorded.\n"
                "3. **Overview**: your income, spending, savings and charts.\n"
                "4. Want to look around first? Open **Demo data** in the sidebar.")
        back, nxt, skip, _ = st.columns([1, 1, 1, 3])
        if step > 1 and back.button("← Back", key="setup-back"):
            st.session_state.setup_step = step - 1
            st.rerun()
        if step < 3 and nxt.button("Next →", type="primary", key="setup-next"):
            st.session_state["setup_currency" if step == 1 else "setup_categories"] = choice
            st.session_state.setup_step = step + 1
            st.rerun()
        if step == 3 and nxt.button("Finish setup", type="primary", key="setup-finish"):
            user_settings.save(conn, user_id, st.session_state.get("setup_currency", "USD"),
                               st.session_state.get("setup_categories", []))
            st.session_state.flash = "Setup saved. You can start adding transactions."
            st.rerun()
        if skip.button("Skip setup", key="setup-skip"):
            user_settings.skip(conn, user_id)
            st.rerun()


def ask_stop_rule(rule_id):
    st.session_state.do_stop_rule = rule_id


def recurring_section(user_id):
    """SCG-79: the user's active recurring rules, each with a Stop button."""
    rule_id = st.session_state.pop("do_stop_rule", None)
    if rule_id:
        try:
            recurring.stop_rule(conn, user_id, rule_id)
            st.success("Stopped. No new entries will be added for that rule.")
        except ValueError:
            pass
    rules = recurring.list_rules(conn, user_id)
    if not rules:
        return
    st.subheader("Your recurring entries")
    for r in rules:
        left, right = st.columns([5, 1], vertical_alignment="center")
        left.write(recurring.describe(r).replace("$", "\\$"))
        right.button("Stop", key=f"stop-rule-{r['id']}", on_click=ask_stop_rule, args=(r["id"],))


def transfer_form(user_id):
    """SCG-160: move money between your own accounts (not income, not spending)."""
    st.caption("Moving money between your own accounts, e.g. taking cash from an ATM. "
               "It is not income or spending, so totals don't change.")
    c1, c2 = st.columns(2)
    currency = c1.radio("Currency", tx.CURRENCIES, horizontal=True, key="transfer-cur")
    tx_date = c2.date_input("Date", value=date.today(), max_value=date.today(), key="transfer-date")
    with st.form("add_transfer", clear_on_submit=True, border=False):
        c3, c4, c5 = st.columns(3)
        amount = c3.number_input(f"Amount ({currency})", min_value=0.0,
                                 step=0.25 if currency == "USD" else 500.0,
                                 format="%.2f" if currency == "USD" else "%.0f")
        from_account = c4.selectbox("From", trf.ACCOUNTS, index=trf.ACCOUNTS.index("Mobile banking / QR"))
        to_account = c5.selectbox("To", trf.ACCOUNTS, index=trf.ACCOUNTS.index("Cash"))
        note = st.text_input("Note (optional)", max_chars=200, placeholder="e.g. ATM near campus")
        saved = st.form_submit_button("Save transfer", type="primary")
    if saved:
        t = trf.Transfer(tx_date, amount, currency, from_account, to_account, note)
        problems = trf.validate_transfer(t)
        if problems:
            for p in problems:
                st.error(p)
        else:
            trf.add_transfer(conn, user_id, t)
            st.success(f"Saved transfer: {theme.money(amount, currency)} from {from_account} "
                       f"to {to_account}. Not counted as spending.".replace("$", "\\$"))


def edit_page(user_id):
    rows = tx.filter_transactions(conn, user_id)
    tx_id = st.session_state.get("edit_id")
    row = next((r for r in rows if r["id"] == tx_id), None)
    st.button("← Back to transactions", on_click=stop_edit)
    if row is None:
        st.error("Transaction was not found. It may have been deleted.")
        return
    st.title("Edit transaction")
    st.caption("Change any field, then save. The same checks as Add are used.")
    k = f"edit-{tx_id}"   # keys per row, so editing another row starts fresh
    with st.container(border=True):
        tx_type = st.radio("Transaction type", ["expense", "income"], key=f"{k}-type",
                           index=0 if row["tx_type"] == "expense" else 1,
                           format_func=str.capitalize, horizontal=True)
        c1, c2 = st.columns(2)
        currency = c1.radio("Currency", tx.CURRENCIES, key=f"{k}-cur",
                            index=tx.CURRENCIES.index(row["currency"]), horizontal=True)
        tx_date = c2.date_input("Date", date.fromisoformat(row["tx_date"]),
                                max_value=date.today(), key=f"{k}-date")
        change_currency = change_currency_picker(tx_type, currency, f"{k}-change-cur",
                                                 row.get("change_currency"))
        categories = tx.INCOME_CATEGORIES if tx_type == "income" else tx.EXPENSE_CATEGORIES
        with st.form(f"{k}-form", border=False):
            c3, c4 = st.columns(2)
            amount = c3.number_input(
                f"Amount ({currency})", min_value=0.0, value=float(row["amount"]),
                step=0.25 if currency == "USD" else 500.0,
                format="%.2f" if currency == "USD" else "%.0f")
            category = c4.selectbox(
                "Income source" if tx_type == "income" else "Category", categories,
                index=categories.index(row["category"]) if row["category"] in categories else 0)
            c5, c6 = st.columns(2)
            payment = c5.selectbox(
                "Received as" if tx_type == "income" else "Paid with", tx.PAYMENT_METHODS,
                index=(tx.PAYMENT_METHODS.index(row["payment_method"])
                       if row["payment_method"] in tx.PAYMENT_METHODS else 0))
            note = c6.text_input("Note (optional)", value=row.get("note") or "", max_chars=200)
            change = change_input(change_currency, float(row.get("change_amount") or 0))
            saved = st.form_submit_button("Save changes", type="primary")
    if saved:
        updated = tx.Transaction(tx_date, tx_type, amount, currency, category, payment, note,
                                 change, change_currency if change else "")
        problems = tx.validate_transaction(updated)
        if problems:
            for problem in problems:
                st.error(problem)
        else:
            try:
                tx.update_transaction(conn, user_id, row["id"], updated)
            except ValueError:
                # Deleted meanwhile (another tab, or demo data was reset): don't crash.
                st.warning("This transaction no longer exists, so the change was not saved.")
                st.button("← Back to transactions", key="back-after-missing", on_click=stop_edit)
                return
            st.session_state.flash = (f"Updated: {tx_date} · {tx_type.capitalize()} · {category} · "
                                      f"{theme.money(amount, currency)}.")
            st.session_state.pop("edit_id", None)
            st.rerun()


def leave_study_section(user_id):
    """SCG-159: leave the study and delete my data (export first, then delete everything)."""
    with st.expander("Leave the study and delete my data"):
        st.write("This deletes **all** your data and your account: transactions, transfers, "
                 "recurring entries, imports, budgets, goals, settings and your study permission. "
                 "It cannot be undone.")
        st.download_button("1. Download my data (CSV)", my_data.export_csv(conn, user_id),
                           "smartcash_my_data.csv", "text/csv", key="export-my-data")
        sure = st.checkbox("2. I understand that everything will be deleted.",
                           key="confirm-delete-everything")
        if st.button("3. Delete all my data", type="primary", disabled=not sure,
                     key="delete-everything"):
            reference = my_data.delete_everything(conn, user_id)
            log_out()
            st.session_state.goodbye = reference
            st.rerun()


def import_page(user_id):
    st.title("Import diary")
    st.caption("Upload a CSV exported from the spending diary or Google Form.")
    active_consent = consent.status(conn, user_id)
    if active_consent is None:
        st.subheader("Permission to participate")
        st.info(
            "Participation is voluntary. SmartCash will use your diary records for the "
            "student spending study. Records may contain date, income/expense type, amount, "
            "currency, category, payment method and an optional note. Do not enter your real "
            "name, bank details, account number, phone number or password. Results are shown "
            "only as anonymous summaries. You can withdraw permission at any time.\n\n"
            f"**Deletion:** all diary data is deleted by **{consent.DELETION_DATE}**. "
            "Ask any time and your data is deleted within 7 days.\n\n"
            f"**Questions or deletion requests:** {consent.CONTACT}. "
            "Full consent form: docs/consent-form.md."
        )
        agreed = st.checkbox(
            "I understand this information and voluntarily agree to share my spending diary "
            "records for the SmartCash study.",
            key="diary-consent-agreed",
        )
        if st.button("Give permission and continue", type="primary",
                     disabled=not agreed):
            consent.grant(conn, user_id)
            st.rerun()
        st.caption("The diary upload remains locked until you give permission.")
        leave_study_section(user_id)
        return

    st.success(f"Study permission active (policy {active_consent['policy_version']}).")
    with st.expander("Privacy and permission settings"):
        st.write("You may withdraw permission now. This stops future diary uploads.")
        confirm_withdraw = st.checkbox("I want to withdraw my study permission.",
                                       key="confirm-diary-withdrawal")
        if st.button("Withdraw permission", disabled=not confirm_withdraw):
            consent.withdraw(conn, user_id)
            st.rerun()
    leave_study_section(user_id)
    st.code("tx_date,tx_type,amount,currency,category,payment_method,note,is_demo")
    rejected_history = diary_import.rejection_log(conn, user_id)
    if rejected_history:
        with st.expander(f"Rejected rows history ({len(rejected_history)})"):
            st.dataframe(pd.DataFrame(rejected_history), hide_index=True, width="stretch")
            st.download_button("Download rejected rows CSV",
                               diary_import.rejection_csv(conn, user_id),
                               "smartcash_rejected_rows.csv", "text/csv")
    uploaded = st.file_uploader("Choose a diary CSV", type="csv")
    if not uploaded:
        return
    try:
        uploaded.seek(0)
        headers = diary_import.read_csv(uploaded).fieldnames or []
    except (UnicodeError, ValueError, diary_import.csv.Error) as exc:
        st.error(f"Cannot read CSV: {exc}")
        return
    st.caption("Map your CSV or Google Form headings. Unmapped columns remain in private raw storage; do not upload names or bank details.")
    fields = ['Ignore'] + list(diary_import.CSV_COLUMNS) + ['is_demo', 'source']
    suggested = diary_import.suggested_mapping(headers)
    mapping = {}
    for i, header in enumerate(headers):
        guess = suggested.get(header)
        choice = st.selectbox(header, fields, index=fields.index(guess) if guess in fields else 0,
                              key=f'import-column-{i}-{header}')
        mapping[header] = None if choice == 'Ignore' else choice
    date_labels = {'%Y-%m-%d': 'Year-month-day (2026-11-18)',
                   '%d/%m/%Y': 'Day/month/year (18/11/2026)',
                   '%m/%d/%Y': 'Month/day/year (11/18/2026)'}
    date_format = st.selectbox('Date format in your file', list(date_labels),
                               format_func=date_labels.get)
    if st.button("Import CSV", type="primary"):
        uploaded.seek(0)
        try:
            result = diary_import.import_csv(conn, user_id, uploaded, mapping, date_format)
        except (ValueError, UnicodeError, diary_import.csv.Error) as exc:
            st.error(f"Import stopped: {exc}. Earlier processed rows may have been saved.")
            return
        st.success(f"Read {result['read']} rows. Accepted {result['imported']}. "
                   f"Skipped {result['duplicates']} duplicates. "
                   f"Rejected {len(result['rejected'])}.")
        if result["rejected"]:
            st.error(f"Rejected {len(result['rejected'])} rows.")
            st.dataframe(pd.DataFrame(result["rejected"]), width="stretch")


def _prepared_rows(user_id, start=None, end=None, categories=None):
    """Return this user's rows with a USD value for dashboard screens."""
    rows = tx.filter_transactions(conn, user_id, start, end, categories)
    for row in rows:
        row["usd"] = tx.spent_usd(row)      # paid - change received (SCG-157)
    return rows


CUSTOM_PERIOD = "Custom dates"


def overview_filters():
    """SCG-53: one period + category filter that every number and chart below uses.

    Returns (start, end, categories) or None while the custom dates are incomplete."""
    today = date.today()
    periods = analytics.month_periods(today)
    labels = [label for label, _, _ in periods] + [CUSTOM_PERIOD]
    with st.container(border=True):
        f1, f2 = st.columns([1, 2])
        choice = f1.selectbox("Period", labels, key="ov_period")
        categories = f2.multiselect("Spending categories", tx.EXPENSE_CATEGORIES,
                                    key="ov_categories", placeholder="All categories")
        if choice == CUSTOM_PERIOD:
            selected = st.date_input("Dates", value=(today - timedelta(days=29), today),
                                     max_value=today, key="ov_dates")
            if not isinstance(selected, (tuple, list)) or len(selected) != 2:
                st.info("Choose both a start date and an end date.")
                return None
            start, end = selected
        else:
            _, start, end = next(p for p in periods if p[0] == choice)
    return start, end, categories


def overview_page(user_id):
    """Prototype overview dashboard backed by the user's transactions."""
    st.title("Overview")
    st.caption("Income, spending and savings for a period you choose.")
    show_flash()
    if not tx.filter_transactions(conn, user_id):
        # SCG-158: an empty dashboard says what to do first.
        st.info("Your dashboard is empty. Add your first transaction to see your money picture, "
                "or open Demo data in the sidebar to try the app with fake data.")
        st.button("+ Add your first transaction", type="primary", on_click=go_to_add,
                  key="first-transaction")
    if current_plan() == plans.PREMIUM:
        show_budget_alerts(month_alerts(user_id, budgets.month_key(date.today())))
    picked = overview_filters()
    if picked is None:
        return
    start, end, categories = picked
    if end < start:
        st.error("End date must be on or after start date.")
        return
    # Income has its own categories, so the category filter only narrows spending.
    rows = _prepared_rows(user_id, start, end)
    if categories:
        rows = [r for r in rows if r["tx_type"] != "expense" or r["category"] in categories]
    metrics = analytics.period_metrics(conn, user_id, start, end)
    current, change = metrics["current"], metrics["change"]
    if categories:
        picked_spend = analytics.period_metrics(conn, user_id, start, end, categories)
        spend_value = picked_spend["current"]["spending"]
        spend_change = picked_spend["change"]["spending"]
        spend_label = "Spending (selected)"
    else:
        spend_value, spend_change, spend_label = current["spending"], change["spending"], "Spending"
    cols = st.columns(4)
    cards = [
        ("Income", current["income"], change["income"], False),
        (spend_label, spend_value, spend_change, False),
        ("Net cash flow", current["net"], change["net"], False),
        ("Savings rate", current["savings_rate"], change["savings_rate"], True),
    ]
    for column, (label, value, delta, percent) in zip(cols, cards):
        display = f"{value:.1f}%" if percent else f"${value:,.2f}"
        column.metric(label, display)
        column.caption(analytics.change_text(delta, percentage_points=percent))
    st.caption(f"{start:%d %b %Y}–{end:%d %b %Y}, compared with equal period "
               f"{metrics['previous_start']:%d %b %Y}–{metrics['previous_end']:%d %b %Y}. "
               "Values use transaction-date exchange rates.")
    if categories:
        st.caption(f"Showing spending in {', '.join(categories)} only. "
                   "Income, net cash flow and savings rate always count all categories.")
    left, right = st.columns([1.2, 1])
    with left:
        if not any(r["tx_type"] == "expense" for r in rows):
            st.info("No spending matches these filters. Pick another period or category, "
                    "or add a transaction.")
        else:
            weekly = charts.spending_trend(rows, start, end)
            st.plotly_chart(charts.spending_trend_chart(weekly), width="stretch")
            with st.expander("Show data"):
                st.dataframe(weekly[["week_label", "usd", "moving_average"]].rename(
                    columns={"week_label": "Week", "usd": "Spent (USD)",
                             "moving_average": "4-week average (USD)"}), hide_index=True)
    with right:
        top = charts.top_categories_with_other(rows, limit=7)
        if top.empty:
            st.info("Category totals will appear here when there is spending.")
        else:
            st.altair_chart(charts.category_bars_chart(top, "Spending by category",
                                                       "Top 7 categories + Other, USD"),
                            width="stretch")
            with st.expander("Show data"):
                st.dataframe(top.rename(columns={"category": "Category", "usd": "Spent (USD)"}),
                             hide_index=True)


def remove_budget(month, category):
    # Only remember the choice; the page deletes it with this run's connection.
    st.session_state.do_remove_budget = (month, category)


def budgets_page(user_id):
    """SCG-56: monthly category budgets saved in the database (Free: up to 3, Premium: no limit)."""
    st.title("Monthly budgets")
    max_budgets = plans.budget_limit(current_plan())
    st.caption("Set spending limits by category and see what is left (USD). " + (
        f"Free plan: up to {max_budgets} budgets a month." if max_budgets
        else "Premium plan: as many budgets as you like."))
    today = date.today()
    this_month = budgets.month_key(today)
    next_month = budgets.month_key(budgets.month_end(this_month) + timedelta(days=1))
    months = [next_month, this_month]
    previous = budgets.month_start(this_month)
    for _ in range(5):
        previous = (previous - timedelta(days=1)).replace(day=1)
        months.append(budgets.month_key(previous))
    month = st.selectbox("Month", months, index=1, key="budget_month",
                         format_func=lambda m: f"{budgets.month_start(m):%B %Y}")

    pending = st.session_state.pop("do_remove_budget", None)
    if pending:
        budgets.delete_budget(conn, user_id, *pending)
        st.session_state.flash = f"Removed the {pending[1]} budget."
    show_flash()

    saved = budgets.list_budgets(conn, user_id, month)
    full = max_budgets is not None and len(saved) >= max_budgets
    with st.expander("Add or update a budget", expanded=not saved):
        if full:
            st.caption(f"You have {max_budgets} of {max_budgets} budgets this month. You can "
                       "change their limits, or remove one to add another category.")
            show_lock(f"More than {max_budgets} budgets a month")
            if len(saved) > max_budgets:
                st.caption("Budgets added on Premium stay, but you can't add more on Free.")
        with st.form("budget_form"):
            options = list(saved) if full else tx.EXPENSE_CATEGORIES
            category = st.selectbox("Category", options)
            limit = st.number_input("Monthly limit (USD)", min_value=1.0,
                                    value=float(saved.get(category, 50.0)), step=5.0)
            submitted = st.form_submit_button("Save budget", type="primary")
        if submitted:
            try:
                budgets.save_budget(conn, user_id, month, category, limit, max_budgets)
            except ValueError as problem:
                st.error(str(problem))
            else:
                # Rerun so the list, the counter and the form's choices all show the new budget.
                st.session_state.flash = f"Budget saved for {category}."
                st.rerun()

    if not saved:
        st.info("No budgets for this month yet. Add one above.")
        return
    st.caption(f"{len(saved)} of {max_budgets} budgets used." if max_budgets
               else f"{len(saved)} budget{'' if len(saved) == 1 else 's'} (no limit on Premium).")
    spent = budgets.spent_by_category(conn, user_id, month, today)
    found = budgets.alerts(spent, saved, month)
    if current_plan() == plans.PREMIUM:
        show_budget_alerts(found)
    elif found:
        show_lock("Overspending alerts at 80% and 100%")
    for category, limit in saved.items():
        amount = float(spent.get(category, 0))
        status, colour, ratio = budgets.status(amount, limit)
        left = limit - amount
        left_text = (f"\\${left:,.2f} left" if left >= 0 else f"\\${-left:,.2f} over")
        text_col, button_col = st.columns([6, 1], vertical_alignment="center")
        text_col.markdown(
            f"**{category}** — \\${amount:,.2f} of \\${limit:,.2f} · {left_text}<br>"
            f"<div class='sc-budget-track'><div class='sc-budget-fill {colour}' "
            f"style='width:{ratio * 100:.0f}%'></div></div>"
            f"<span class='sc-budget-status {colour}'>{status}</span>",
            unsafe_allow_html=True)
        button_col.button("Remove", key=f"rm-budget-{month}-{category}",
                          on_click=remove_budget, args=(month, category))
        st.write("")


def forecast_page(user_id):
    """SCG-62: history + next-week estimate, how accurate it has been, and an estimate note."""
    st.title("Next week forecast")
    st.caption("An estimate based on your last 4 full weeks — not a promise.")
    # 12 weeks of history: the chart shows the last 8, the accuracy check uses all 12.
    rows = _prepared_rows(user_id, charts.week_start(date.today()) - timedelta(weeks=12),
                          date.today())
    history, so_far = charts.weekly_totals(rows, weeks=12)
    weekly = history.tail(8).reset_index(drop=True)
    fc = charts.forecast(weekly)
    if fc is None:
        st.info("Add at least one full week of spending to get a forecast.")
        return
    accuracy = charts.forecast_accuracy(history)
    if accuracy is None:
        accuracy_card = ("Accuracy", "Not yet", "needs 5+ weeks of history", theme.PURPLE)
    else:
        weeks = len(accuracy["checks"])
        share = f" (about {accuracy['percent']}%)" if accuracy["percent"] is not None else ""
        accuracy_card = ("Usually off by", f"${accuracy['mae']:,.2f}",
                         f"average over {weeks} past week{'s' if weeks != 1 else ''}{share}",
                         theme.PURPLE)
    premium = current_plan() == plans.PREMIUM
    # SCG-65: range from the model's past errors (Premium only; Free never computes or shows it)
    rng = charts.likely_range(fc, accuracy) if premium else None
    if rng:
        fc = {**fc, "low": rng["low"], "high": rng["high"]}
        how = (f"estimate ± usual error · {rng['hits']} of {rng['checked']} past weeks inside"
               if rng["from_errors"] else "lowest to highest recent week (5+ weeks: from errors)")
        range_card = ("Likely range", f"${rng['low']:,.0f} - ${rng['high']:,.0f}", how, theme.TEAL)
    else:
        range_card = ("Likely range", "🔒 Premium", "turn on Premium to see it", theme.TEAL)
    st.markdown(theme.cards([
        ("Likely spending", f"${fc['estimate']:,.2f}", "average of last 4 full weeks", theme.BLUE),
        range_card,
        accuracy_card,
        ("This week so far", f"${so_far:,.2f}", "week not finished", theme.AMBER),
    ]), unsafe_allow_html=True)
    st.altair_chart(charts.forecast_chart(charts.trim_leading_empty_weeks(weekly), fc,
                                          show_range=premium), width="stretch")
    if not premium:
        show_lock("The likely range around the forecast")
    st.markdown(
        "<div class='sc-note'><b>This is an estimate.</b> It assumes next week looks like the "
        "last 4 weeks. Holidays, payday or one-off costs can make the real amount higher or "
        "lower.</div>", unsafe_allow_html=True)
    with st.expander("Show data"):
        st.dataframe(weekly[["week_label", "usd"]].rename(
            columns={"week_label": "Week", "usd": "Spent (USD)"}), hide_index=True)
    if accuracy is not None:
        with st.expander("How accurate has it been?"):
            st.caption("For each past week, the same method estimated it from the 4 weeks "
                       "before. This compares that estimate with what was really spent.")
            st.dataframe(accuracy["checks"].rename(columns={
                "week_label": "Week", "estimate": "Estimate (USD)", "actual": "Actual (USD)",
                "off_by": "Off by (USD)"}), hide_index=True)


def study_insights_page(user_id):
    """SCG-54: group-level findings for the lecturer, from aggregated data only."""
    st.title("Study insights")
    st.caption("Group-level spending patterns across everyone using SmartCash.")
    st.markdown(
        "<div class='sc-note'><b>Privacy first</b> Every chart combines all users. "
        "It shows averages and shares only: no names, notes or individual records. "
        "Demo and synthetic data are left out.</div>",
        unsafe_allow_html=True)
    frame, people = study.group_expenses(conn)
    if frame.empty:
        st.info("No real spending recorded yet. Insights appear once people add transactions. "
                "Demo and synthetic data are never included.")
        return
    # SCG-44: likely typing mistakes are left out so they don't distort the charts.
    flagged = outliers.flag(frame)
    frame = outliers.clean(frame, flagged)
    shares = study.category_share(frame)
    days = (frame.tx_date.max() - frame.tx_date.min()).days + 1
    st.markdown(theme.cards([
        ("People in the group", str(people), "users with spending", theme.BLUE),
        ("Days covered", str(days), f"{frame.tx_date.min():%d %b %Y} – "
                                    f"{frame.tx_date.max():%d %b %Y}", theme.TEAL),
        ("Top category", str(shares.category.iloc[0]),
         f"{shares.share_percent.iloc[0]:.1f}% of spending", theme.PURPLE),
    ]), unsafe_allow_html=True)

    curve = study.payday_curve(frame, people)
    st.altair_chart(charts.payday_curve_chart(curve), width="stretch")
    with st.expander("Show data"):
        st.dataframe(curve.rename(columns={"day_of_month": "Day of month",
                                           "usd": "Average per person (USD)"}), hide_index=True)
    with st.expander("Statistical test (H1: spending after payday)"):
        try:
            h1_result = stats_test.payday_spending_test(conn)
        except ValueError as exc:
            st.caption(str(exc))
            if st.checkbox("Preview H1 test with demo data (not a real study finding)",
                           key="h1_demo_preview"):
                try:
                    preview = stats_test.payday_spending_test(conn, include_demo=True)
                except ValueError as preview_exc:
                    st.caption(str(preview_exc))
                else:
                    st.markdown(stats_test.format_payday_result(preview))
        else:
            st.markdown(stats_test.format_payday_result(h1_result))
            if h1_result["should_warn"]:
                st.warning(
                    f"Post-payday warning supported: spending is significantly higher "
                    f"during the {h1_result['window_days']} days after income arrives.",
                    icon="⚠️",
                )

    left, right = st.columns([1, 1.4])
    with left:
        split = study.weekday_vs_weekend(frame, people)
        st.altair_chart(charts.weekday_weekend_chart(split), width="stretch")
        with st.expander("Show data"):
            st.dataframe(split.rename(columns={"day_type": "Day type",
                                               "usd": "Average per person (USD)"}),
                         hide_index=True)
        with st.expander("Statistical test (H2: weekday vs weekend)"):
            try:
                result = stats_test.weekend_spending_test(frame, people)
            except ValueError as exc:
                st.caption(str(exc))
            else:
                st.markdown(stats_test.format_result(result))
    with right:
        st.altair_chart(charts.category_share_chart(shares), width="stretch")
        with st.expander("Show data"):
            st.dataframe(shares.rename(columns={"category": "Category",
                                                "usd": "Group total (USD)",
                                                "share_percent": "Share (%)"}), hide_index=True)
    show_outlier_summary(flagged)


def show_outlier_summary(flagged):
    """SCG-44: how many unusual expenses were found and what happened to them (counts only)."""
    removed = int((flagged.decision == outliers.REMOVE).sum()) if len(flagged) else 0
    with st.expander(f"Unusual expenses: {len(flagged)} found, {removed} removed"):
        st.caption(f"Rule: in each category with at least {outliers.MIN_ROWS} expenses, an "
                   f"amount outside Q1 - {outliers.IQR_FACTOR} x IQR to Q3 + "
                   f"{outliers.IQR_FACTOR} x IQR is unusual. Amounts over "
                   f"{outliers.ERROR_RATIO}x the category median in everyday categories are "
                   "treated as typing mistakes and left out of the charts above; every other "
                   "unusual amount is kept. Nothing is deleted from anyone's records.")
        if flagged.empty:
            st.write("No unusual expenses right now.")
            return
        st.dataframe(outliers.summary(flagged).rename(columns={
            "category": "Category", "direction": "Unusually", "decision": "Decision",
            "expenses": "Expenses"}), hide_index=True)
        reasons = flagged.drop_duplicates(["category", "direction", "decision"])
        for _, row in reasons.iterrows():
            st.markdown(f"- **{row.decision}**: {row.reason}".replace("$", "\\$"))


# ---------------- SCG-76: Premium savings goals ----------------
def reports_page(user_id):
    """SCG-77 (Premium): monthly report with KPIs, categories and budget results (PDF/CSV)."""
    st.title("Monthly report")
    st.caption("Your month on one page: KPIs, spending by category and budget results. "
               "Download it as PDF or CSV to keep or share.")
    if current_plan() != plans.PREMIUM:
        show_lock("Monthly PDF/CSV reports")
        return
    month = st.selectbox("Month", reports.months_to_offer(), key="report_month",
                         format_func=lambda m: f"{budgets.month_start(m):%B %Y}")
    report = reports.monthly_report(conn, user_id, month)
    if report["partial"]:
        st.caption(f"{report['title']} isn't finished yet: the report covers "
                   f"{report['start']:%d %b} to {report['end']:%d %b %Y}.")
    k = report["kpis"]
    st.markdown(theme.cards([
        ("Income", f"${k['income']:,.2f}", "USD equivalent", theme.GREEN),
        ("Spending", f"${k['spending']:,.2f}", "paid minus change", theme.AMBER),
        ("Net cash flow", f"{'-' if k['net'] < 0 else ''}${abs(k['net']):,.2f}",
         "income minus spending", theme.BLUE),
        ("Savings rate", f"{k['savings_rate']:.1f}%", "of income", theme.TEAL),
    ]), unsafe_allow_html=True)
    st.markdown(reports.summary_sentence(report).replace("$", "\\$"))

    left, right = st.columns(2)
    with left:
        st.subheader("Spending by category")
        if report["categories"]:
            st.dataframe(pd.DataFrame(report["categories"]).rename(columns={
                "category": "Category", "usd": "Spent (USD)", "share_percent": "Share (%)"}),
                hide_index=True, width="stretch")
        else:
            st.info("No spending this month.")
    with right:
        st.subheader("Budget results")
        if report["budgets"]:
            st.dataframe(pd.DataFrame(report["budgets"]).rename(columns={
                "category": "Category", "limit_usd": "Budget (USD)", "spent_usd": "Spent (USD)",
                "left_usd": "Left (USD)", "used_percent": "Used (%)", "status": "Status"}),
                hide_index=True, width="stretch")
        else:
            st.info("No budgets for this month. Set them on the Budgets page.")

    name = f"smartcash_report_{month}"
    pdf_col, csv_col, _ = st.columns([1, 1, 3])
    pdf_col.download_button("Download PDF", reports.to_pdf(report), f"{name}.pdf",
                            "application/pdf", type="primary")
    csv_col.download_button("Download CSV", reports.to_csv(report), f"{name}.csv", "text/csv")


GOAL_STYLE = {goals.REACHED: st.success, goals.ON_TRACK: st.success, goals.TIGHT: st.warning,
              goals.NO_HISTORY: st.info, goals.UNLIKELY: st.error, goals.PASSED: st.error}


def goal_action(action, goal_id):
    # Only remember the click; the page does the work with this run's connection.
    amount = st.session_state.get(f"goal-amount-{goal_id}", 0.0)
    st.session_state.do_goal_action = (action, goal_id, amount)


def goals_page(user_id):
    """SCG-76 (Premium): a goal, a target date, progress and a feasibility estimate."""
    st.title("Savings goals")
    st.caption("Saving for something big? Set a target and a date, and see if your pace "
               "gets you there.")
    if current_plan() != plans.PREMIUM:
        show_lock("Savings goals")
        return

    pending = st.session_state.pop("do_goal_action", None)
    if pending:
        action, goal_id, amount = pending
        try:
            if action == "delete":
                goals.delete_goal(conn, user_id, goal_id)
                st.session_state.flash = "Goal removed."
            else:
                goals.add_saving(conn, user_id, goal_id, amount)
                st.session_state.flash = (f"Added ${amount:,.2f} to the goal." if amount > 0
                                          else f"Took ${-amount:,.2f} out of the goal.")
        except ValueError as problem:
            st.error(str(problem).replace("$", "\\$"))
    show_flash()

    saved_goals = goals.list_goals(conn, user_id)
    today = date.today()
    with st.expander("Add a goal", expanded=not saved_goals):
        with st.form("goal_form", clear_on_submit=True):
            name = st.text_input("Goal", max_chars=goals.MAX_NAME, placeholder="e.g. New laptop")
            c1, c2, c3 = st.columns(3)
            target = c1.number_input("Target (USD)", min_value=1.0, value=300.0, step=10.0)
            already = c2.number_input("Already saved (USD)", min_value=0.0, value=0.0, step=5.0)
            when = c3.date_input("Target date", value=today + timedelta(days=180),
                                 min_value=today + timedelta(days=1))
            submitted = st.form_submit_button("Save goal", type="primary")
        if submitted:
            try:
                goals.create_goal(conn, user_id, name, target, when, already)
            except ValueError as problem:
                st.error(str(problem).replace("$", "\\$"))
            else:
                st.session_state.flash = f"Goal saved: {name.strip()}."
                st.rerun()

    if not saved_goals:
        st.info("No goals yet. Add one above.")
        return
    avg, months = goals.average_monthly_saving(conn, user_id)
    if avg is None:
        st.caption("Feasibility uses your average monthly saving (income minus spending), "
                   "which needs at least one full month of records.")
    else:
        st.caption(f"Feasibility compares each goal with what you saved on average "
                   f"(income minus spending) in your last {months} full month"
                   f"{'s' if months != 1 else ''}: \\${avg:,.2f} a month. It is an estimate.")
    for goal in saved_goals:
        check = goals.feasibility(goal, avg)
        with st.container(border=True):
            st.markdown(
                f"**{goal['name'].replace('$', '')}** — \\${goal['saved_usd']:,.2f} of "
                f"\\${goal['target_usd']:,.2f} ({check['percent']:.0f}%) · "
                f"target date {goal['target_date']:%d %b %Y}")
            st.progress(check["percent"] / 100)
            GOAL_STYLE[check["status"]](
                f"**{check['status']}.** {check['message']}".replace("$", "\\$"))
            amount_col, add_col, delete_col = st.columns([3, 1, 1], vertical_alignment="bottom")
            amount_col.number_input("Put aside (USD, negative to take out)", value=10.0, step=5.0,
                                    key=f"goal-amount-{goal['id']}")
            add_col.button("Add", key=f"goal-add-{goal['id']}", on_click=goal_action,
                           args=("add", goal["id"]))
            delete_col.button("Delete", key=f"goal-delete-{goal['id']}", on_click=goal_action,
                              args=("delete", goal["id"]))


def plans_page():
    """SCG-64: what Free and Premium include, with locks on Premium features in Free mode."""
    st.title("Plans")
    plan = current_plan()
    st.caption("See what each plan includes. Use the Premium plan (demo) switch in the "
               "sidebar to try Premium. This is a demo: there are no real payments.")
    st.markdown(theme.cards([
        ("Your plan", plan, "switch it in the sidebar", theme.BLUE),
        ("Free", "$0", f"core money tracking, up to {plans.FREE_BUDGET_LIMIT} budgets",
         theme.TEAL),
        ("Premium", "Demo", "everything in Free plus the 🔒 features", theme.PURPLE),
    ]), unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(plans.feature_rows(plan)), hide_index=True, width="stretch")
    if plan == plans.FREE:
        st.caption("🔒 = locked on Free. Turn on Premium plan (demo) to unlock.")


# ---------------- Main app (logged in) ----------------
def main_app(user):
    st.markdown(theme.TOPBAR, unsafe_allow_html=True)
    with st.sidebar:
        st.caption("WORKSPACE")
        if st.session_state.get("page") not in PAGES:   # e.g. a hidden page from an old session
            st.session_state.page = "Transactions"
        st.radio("Menu", PAGES, key="page", label_visibility="collapsed",
                 on_change=on_menu_change)
        st.caption("Your money workspace")

        st.toggle("Premium plan (demo)", key="premium_demo",
                  help="Switch between Free and Premium to see what upgrading gives. "
                       "Demo only: no real payments.")
        st.caption(f"Plan: **{current_plan()}** · demo only, no payments")

        with st.expander("Demo data"):
            st.caption("3 months of realistic but FAKE student data, only in your account. "
                       "Every note starts with \"Demo:\". Never used for findings.")
            if st.button(tx.DEMO_BUTTON, key="add-demo", width="stretch"):
                tx.reset_demo_data(conn, user["id"])   # replaces old demo rows, never stacks them
                st.rerun()
            if st.button("Remove demo data", width="stretch"):
                tx.clear_demo_data(conn, user["id"])
                st.rerun()

        st.markdown(f"<div class='sc-user'>Logged in as <b>{theme.escape(user['username'])}</b></div>",
                    unsafe_allow_html=True)
        st.button("Log out", on_click=log_out, width="stretch")
        st.markdown(theme.PRIVACY, unsafe_allow_html=True)

    if user_settings.needs_setup(conn, user["id"]):
        setup_panel(user["id"])
    recurring.run_due(conn, user["id"])        # SCG-79: add recurring entries that are due

    if tx.has_demo_data(conn, user["id"]):
        st.markdown("<div class='sc-demo'>🧪 <b>Demo data</b> &middot; this account shows fake "
                    "demo transactions for the presentation. Remove them in the sidebar under "
                    "<i>Demo data</i>.</div>", unsafe_allow_html=True)

    if st.session_state.get("edit_id"):
        edit_page(user["id"])
    elif st.session_state.page == "Overview":
        overview_page(user["id"])
    elif st.session_state.page == "Budgets":
        budgets_page(user["id"])
    elif st.session_state.page == "Goals":
        goals_page(user["id"])
    elif st.session_state.page == "Reports":
        reports_page(user["id"])
    elif st.session_state.page == "Forecast":
        forecast_page(user["id"])
    elif st.session_state.page == "Study Insights" and SHOW_STUDY_INSIGHTS:
        study_insights_page(user["id"])
    elif st.session_state.page == "Add transaction":
        add_page(user["id"])
    elif st.session_state.page == "Import diary":
        import_page(user["id"])
    elif st.session_state.page == "Plans":
        plans_page()
    else:
        transactions_page(user["id"])


user = st.session_state.get("user")
if user:
    main_app(user)
else:
    auth_page()
