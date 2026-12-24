"""Statutory due dates. The same rules as baseDues() in index.html; tests/test_duedates.py keeps the two in step.
Months are 0-based here, as in the page: 0 is January."""
import datetime as dt

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NATIONAL = {(1, 26): "Republic Day", (8, 15): "Independence Day", (10, 2): "Gandhi Jayanti"}
YEARLY = {
    3: [(30, "GSTR-4 annual return")],
    4: [(30, "LLP Form 11 annual return"), (31, "Income tax: SFT Form 61A")],
    5: [(15, "Income tax: Form 16 to employees")],
    6: [(31, "Income tax return (non-audit)")],
    8: [(30, "Tax audit report"), (30, "DIR-3 KYC"), (30, "Company AGM (last date)")],
    9: [(14, "ADT-1 auditor appointment"), (30, "AOC-4 financial statements"), (30, "LLP Form 8"),
        (31, "Income tax return (audit cases)"), (31, "Income tax: Form 3CEB transfer pricing report")],
    10: [(29, "MGT-7 / MGT-7A annual return"), (30, "Income tax: ITR for transfer pricing cases")],
    11: [(31, "GSTR-9 / 9C annual return"), (31, "Belated and revised ITR")],
}
ADVANCE = {5: ("1st", "15%"), 8: ("2nd", "45%"), 11: ("3rd", "75%"), 2: ("4th", "100%")}


def holidays():
    from .models import Holiday
    return set(Holiday.objects.values_list("date", flat=True))


def base_dues(year, month, off=None):
    """[{d: day, t: title}] for one month, before any extension."""
    off = holidays() if off is None else off
    pm = (month + 11) % 12
    prev, mid_quarter = MON[pm], (pm - 3) % 12 % 3 < 2
    out = [(30 if month == 3 else 7, f"TDS/TCS deposit for {prev}"), (11, f"GSTR-1 for {prev}")]
    out.append((13, f"IFF for {prev} (optional)" if mid_quarter else f"GSTR-1 for quarter to {prev}"))
    day = dt.date(year, month + 1, 15)
    while day.weekday() == 6 or (day.month, day.day) in NATIONAL or day in off:
        day += dt.timedelta(1)
    out += [(day.day, f"PF and ESI for {prev}"), (20, f"GSTR-3B for {prev}")]
    out.append((25, f"PMT-06 GST payment for {prev}") if mid_quarter
               else (22, "GSTR-3B for quarter (22nd or 24th by state)"))
    if month in (0, 3, 6, 9):
        out.append((18, f"CMP-08 for quarter to {prev}"))
    if month in ADVANCE:
        n, pct = ADVANCE[month]
        out.append((15, f"Income tax: advance tax {n} instalment ({pct})"))
    q = {6: "Q1", 9: "Q2", 0: "Q3", 4: "Q4"}.get(month)
    if q:
        out.append((31, f"TDS return for {q}"))
    out += YEARLY.get(month, [])
    return [{"d": d, "t": t} for d, t in sorted(out, key=lambda x: x[0])]


# Monthly work: how each kind of task gets its date. Text = statutory title, number = the firm's own day.
MONTHLY = {
    "GSTR-1": "GSTR-1 for {m}", "GSTR-3B": "GSTR-3B for {m}", "PF and ESI": "PF and ESI for {m}",
    "TDS deposit": "TDS/TCS deposit for {m}", "GSTR-1 (quarterly)": "GSTR-1 for quarter to {m}",
    "GSTR-3B (quarterly)": "GSTR-3B for quarter (22nd or 24th by state)", "CMP-08 (quarterly)": "CMP-08 for quarter to {m}",
    "Payroll": 1, "Bookkeeping": 10, "Bank reconciliation": 8,
}


def monthly_due(service, year, month):
    """(due date, statutory title) of monthly work for the period year/month (0-based), or None if not due that month."""
    rule = MONTHLY[service]
    ny, nm = (year + 1, 0) if month == 11 else (year, month + 1)
    if isinstance(rule, int):
        return dt.date(ny, nm + 1, rule), ""
    title = rule.format(m=MON[month])
    for x in base_dues(ny, nm):
        if x["t"] == title:
            return dt.date(ny, nm + 1, x["d"]), title
    return None


def extended(client, title, due):
    """The due date for one client after any extension that covers it."""
    from .models import Extension
    best = due
    for e in Extension.objects.filter(active=True, filing=title, old_due=due):
        if (not e.state_list or client.state in e.state_list) and e.new_due > best:
            best = e.new_due
    return best


def refresh_tasks(filing, old_due):
    """Re-date the unfiled tasks that follow a statutory date. Returns the tasks that moved."""
    from .models import Task
    moved = []
    for t in Task.objects.filter(rule_title=filing, rule_due=old_due).exclude(status="Filed").select_related("client"):
        new = extended(t.client, filing, old_due)
        if new != t.due:
            t.due = new
            t.save(update_fields=["due"])
            moved.append(t)
    return moved
