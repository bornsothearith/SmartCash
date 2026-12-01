"""SCG-77 (Premium) monthly report: KPIs, spending by category and budget results,
exported as CSV and as a one-page PDF.

All amounts are USD at the NBC rate of each transaction's day, paid minus change
(SCG-157). Totals come from the same code the app uses (analytics, the
monthly_totals view and budgets), so the report always matches the screens.
"""
import csv
import io
import textwrap
from datetime import date, timedelta

from smartcash import analytics, budgets, summaries

BLUE, INK, MUTED, HEAD = "#1F4E79", "#192B46", "#64748B", "#DCE6F2"


def months_to_offer(today=None, count=12):
    """['2026-12', '2026-11', ...]: this month first, then the months before."""
    first = (today or date.today()).replace(day=1)
    keys = []
    for _ in range(count):
        keys.append(budgets.month_key(first))
        first = (first - timedelta(days=1)).replace(day=1)
    return keys


def monthly_report(conn, user_id, month, today=None):
    """Everything the report shows, for one user and month ('YYYY-MM')."""
    today = today or date.today()
    start = budgets.month_start(month)
    end = min(budgets.month_end(month), today)
    if start > today:
        raise ValueError("That month hasn't started yet.")
    current = analytics.period_metrics(conn, user_id, start, end)["current"]
    rows = summaries.monthly(conn, user_id, month, month)
    spending = summaries.by_category([r for r in rows if r["tx_type"] == "expense"])
    total = sum(spending.values())
    categories = [{"category": c, "usd": round(v, 2),
                   "share_percent": round(v / total * 100, 1) if total else 0.0}
                  for c, v in sorted(spending.items(), key=lambda kv: -kv[1])]
    budget_rows = []
    for category, limit in budgets.list_budgets(conn, user_id, month).items():
        spent = round(spending.get(category, 0.0), 2)
        label, _, _ = budgets.status(spent, limit)
        budget_rows.append({"category": category, "limit_usd": limit, "spent_usd": spent,
                            "left_usd": round(limit - spent, 2),
                            "used_percent": round(spent / limit * 100) if limit else 0,
                            "status": label})
    return {
        "month": month,
        "title": f"{start:%B %Y}",
        "start": start, "end": end,
        "partial": end < budgets.month_end(month),
        "kpis": {"income": round(current["income"], 2), "spending": round(current["spending"], 2),
                 "net": round(current["net"], 2),
                 "savings_rate": round(current["savings_rate"], 1)},
        "transactions": sum(r["tx_count"] for r in rows),
        "categories": categories,
        "budgets": budget_rows,
    }


def summary_sentence(report):
    k = report["kpis"]
    if not report["transactions"]:
        return f"No transactions recorded in {report['title']}."
    top = (f" The biggest category was {report['categories'][0]['category']} "
           f"({report['categories'][0]['share_percent']:.1f}% of spending)."
           if report["categories"] else "")
    over = [b["category"] for b in report["budgets"] if b["status"] == "Over budget"]
    budget_text = ""
    if report["budgets"]:
        budget_text = (f" Over budget: {', '.join(over)}." if over
                       else f" All {len(report['budgets'])} budget(s) kept.")
    verb = "saved" if k["net"] >= 0 else "overspent"
    rate = f" ({k['savings_rate']:.1f}% of income)" if k["income"] else ""
    return (f"In {report['title']} you earned ${k['income']:,.2f} and spent ${k['spending']:,.2f}, "
            f"so you {verb} ${abs(k['net']):,.2f}{rate}."
            f"{top}{budget_text}")


# ---------------- CSV ----------------
def to_csv(report):
    """One CSV with a 'section' column: KPI, Category and Budget rows."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["section", "item", "usd", "limit_usd", "left_usd", "percent", "status"])
    k = report["kpis"]
    w.writerow(["Report", f"{report['title']} ({report['start']} to {report['end']})",
                "", "", "", "", "partial month" if report["partial"] else "full month"])
    w.writerow(["KPI", "Income", f"{k['income']:.2f}", "", "", "", ""])
    w.writerow(["KPI", "Spending", f"{k['spending']:.2f}", "", "", "", ""])
    w.writerow(["KPI", "Net cash flow", f"{k['net']:.2f}", "", "", "", ""])
    w.writerow(["KPI", "Savings rate", "", "", "", f"{k['savings_rate']:.1f}", ""])
    w.writerow(["KPI", "Transactions", "", "", "", "", report["transactions"]])
    for c in report["categories"]:
        w.writerow(["Category", c["category"], f"{c['usd']:.2f}", "", "",
                    f"{c['share_percent']:.1f}", ""])
    for b in report["budgets"]:
        w.writerow(["Budget", b["category"], f"{b['spent_usd']:.2f}", f"{b['limit_usd']:.2f}",
                    f"{b['left_usd']:.2f}", b["used_percent"], b["status"]])
    return out.getvalue().encode("utf-8")


# ---------------- PDF ----------------
def _table(ax, header, rows, widths):
    ax.axis("off")
    if not rows:
        ax.text(0, 0.9, "Nothing to show for this month.", color=MUTED, fontsize=9,
                transform=ax.transAxes, va="top")
        return
    # Fill the full width of the axes (lined up with the headings and cards), 0.22 in per row.
    fig_h = ax.figure.get_figheight()
    axes_h = ax.get_position().height * fig_h
    height = min((len(rows) + 1) * 0.22 / axes_h, 1.0)
    table = ax.table(cellText=rows, colLabels=header, colWidths=widths, cellLoc="left",
                     colLoc="left", bbox=[0, 1 - height, 1, height])
    table.auto_set_font_size(False)
    table.set_fontsize(8.5)
    for (row, _), cell in table.get_celld().items():
        cell.PAD = 0.03                  # text close to the left edge of each cell
        cell.set_edgecolor("#A6A6A6")
        cell.set_linewidth(.5)
        if row == 0:
            cell.set_facecolor(HEAD)
            cell.get_text().set_fontweight("bold")


def to_pdf(report):
    """A one-page A4 PDF of the report (matplotlib, already a SmartCash dependency)."""
    from matplotlib.figure import Figure
    from matplotlib.patches import FancyBboxPatch

    fig = Figure(figsize=(8.27, 11.69))
    fig.text(.07, .955, "SmartCash monthly report", fontsize=18, fontweight="bold", color=BLUE)
    period = (f"{report['start']:%d %b %Y} to {report['end']:%d %b %Y}"
              + (" (month not finished)" if report["partial"] else ""))
    fig.text(.07, .93, f"{report['title']}  ·  {period}", fontsize=10.5, color=INK)
    fig.text(.07, .905, "USD at the NBC rate of each transaction's day; spent = paid - change.",
             fontsize=8, color=MUTED)

    k = report["kpis"]
    cards = [("Income", f"${k['income']:,.2f}"), ("Spending", f"${k['spending']:,.2f}"),
             ("Net cash flow", f"{'-' if k['net'] < 0 else ''}${abs(k['net']):,.2f}"),
             ("Savings rate", f"{k['savings_rate']:.1f}%")]
    for i, (label, value) in enumerate(cards):
        x = .07 + i * .22
        fig.patches.append(FancyBboxPatch(
            (x, .825), .2, .062, boxstyle="round,pad=0.004", transform=fig.transFigure,
            facecolor="#F3F6FA", edgecolor="#D0D7E2", linewidth=.6))
        fig.text(x + .012, .87, label, fontsize=8.5, color=MUTED)
        fig.text(x + .012, .837, value, fontsize=13, fontweight="bold", color=INK)

    fig.text(.07, .79, textwrap.fill(summary_sentence(report), 105), fontsize=9, color=INK,
             va="top")

    fig.text(.07, .72, "Spending by category", fontsize=12, fontweight="bold", color=BLUE)
    _table(fig.add_axes([.07, .43, .86, .28]), ["Category", "Spent (USD)", "Share"],
           [[c["category"], f"${c['usd']:,.2f}", f"{c['share_percent']:.1f}%"]
            for c in report["categories"]], [.55, .25, .2])

    fig.text(.07, .4, "Budget results", fontsize=12, fontweight="bold", color=BLUE)
    _table(fig.add_axes([.07, .09, .86, .3]),
           ["Category", "Budget", "Spent", "Left", "Used", "Status"],
           [[b["category"], f"${b['limit_usd']:,.2f}", f"${b['spent_usd']:,.2f}",
             f"{'-' if b['left_usd'] < 0 else ''}${abs(b['left_usd']):,.2f}",
             f"{b['used_percent']}%", b["status"]] for b in report["budgets"]],
           [.3, .14, .14, .14, .1, .18])

    fig.text(.07, .04, f"{report['transactions']} transaction(s). Made with SmartCash "
             "(Premium). Private: contains your own spending only.", fontsize=7.5, color=MUTED)
    buf = io.BytesIO()
    fig.savefig(buf, format="pdf", metadata={"Title": f"SmartCash report {report['title']}"})
    return buf.getvalue()
