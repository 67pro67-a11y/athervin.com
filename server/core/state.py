"""What the page is given. Each person receives only their own data: the public gets the catalogue and due dates,
a client gets their own records, and staff get everything."""
from decimal import Decimal

from django.db.models import Prefetch
from django.utils import timezone

from .duedates import MONTHLY, monthly_due
from .models import (BankRecon, BillDoc, Certificate, Client, Comment, Document, Engagement, Expert, Extension, Firm,
                     Holiday, NoticeSource, Order, Payment, Plan, Query, Service, ServiceGroup, Task, User, lines)


def num(d):
    d = Decimal(d)
    return int(d) if d == d.to_integral_value() else float(d)


def stamp(t):
    return timezone.localtime(t).strftime("%Y-%m-%dT%H:%M:%S+05:30") if t else ""


def catalogue():
    out = {"cats": [], "services": [], "experts": [], "catExpert": {}, "serviceExpert": {}}
    for e in Expert.objects.all():
        out["experts"].append({"id": e.key, "n": e.name, "i": e.initials, "h": e.hue, "d": e.description})
    for g in ServiceGroup.objects.select_related("expert"):
        out["cats"].append({"id": g.key, "name": g.name, "blurb": g.blurb, "desc": g.description})
        out["catExpert"][g.key] = g.expert.key
    for s in Service.objects.filter(active=True).select_related("group", "expert").prefetch_related("plans"):
        x = {"id": s.key, "cat": s.group.key, "name": s.name, "blurb": s.blurb, "desc": s.description,
             "price": s.price, "per": s.per}
        if s.govt_fee:
            x["gov"] = 1
        if s.documents.strip():
            x["docs"] = lines(s.documents)
        if s.steps:
            x["steps"] = s.steps
        plans = [{"n": p.name, "p": p.price, "b": p.per, "i": lines(p.items), **({"f": 1} if p.featured else {})}
                 for p in s.plans.all()]
        if plans:
            x["plans"] = plans
        if s.expert:
            out["serviceExpert"][s.key] = s.expert.key
        out["services"].append(x)
    return out


def firm_data(full):
    f = Firm.get()
    x = {"n": f.name, "addr": f.address, "city": f.city, "st": f.state, "hello": f.hello_email, "ph": f.phone,
         "ready": f.ready}
    if full:
        x.update(pan=f.pan, gst=f.gstin, email=f.email, bank=f.bank, frn=f.frn)
    return x


def client_data(c):
    return {"c": c.code, "n": c.name, "e": c.entity, "pan": c.pan, "gst": c.gstin, "st": c.gstin[:2], "id": c.reg_id,
            "addr": c.address, "pos": c.state, "email": c.email, "ph": c.phone, "sample": c.sample,
            "p": c.partner.code if c.partner else "", "m": c.manager.code if c.manager else ""}


def bill_data(b):
    x = {"t": b.kind, "no": b.no, "d": b.date.isoformat(), "c": b.client.code if b.client else "", "name": b.name,
         "gstin": b.gstin, "addr": b.address, "pos": b.pos, "email": b.email, "ph": b.phone,
         "lines": [{"d": l.description, "sac": l.sac, "amt": num(l.amount)} for l in b.lines.all()],
         "gov": num(b.govt_fee), "govd": b.govt_label, "taxable": num(b.taxable), "cgst": num(b.cgst), "sgst": num(b.sgst),
         "igst": num(b.igst), "total": num(b.total), "round": num(b.round_off), "intra": not b.igst and bool(b.cgst or b.pos == Firm.get().state)}
    if b.against:
        x.update(ref=b.against.no, reason=b.reason)
    return x


def task_data(t):
    return {"id": t.id, "c": t.client.code, "s": t.service, "per": t.period, "due": t.due.isoformat(), "st": t.status,
            "a": t.assignee.code, "r": t.reviewer.code, "sum": t.summary, "ref": t.reference, "ap": stamp(t.approved_at),
            "apBy": t.approved_by, "notes": [{"by": n.by.name, "at": stamp(n.at), "text": n.text,
                                             "client": n.by.role == "client"} for n in t.comments.all()]}


def extension_data(e):
    return {"id": e.id, "y": e.old_due.year, "m": e.old_due.month - 1, "od": e.old_due.day, "t": e.filing,
            "nd": e.new_due.isoformat(), "src": e.source, "no": e.notice, "cov": e.states and "States " + e.states or "All taxpayers",
            "at": stamp(e.created), "url": e.url, "wide": not e.state_list}


def next_period():
    """The earliest month, from last month on, that still has monthly work without a task."""
    today = timezone.localdate()
    start = today.year * 12 + today.month - 2
    eng = list(Engagement.objects.select_related("client"))
    have = set(Task.objects.values_list("client_id", "service", "period"))
    from .duedates import MON
    for i in range(start, start + 3):
        y, m = divmod(i, 12)
        if any(monthly_due(e.service, y, m) and (e.client_id, e.service, f"{MON[m]} {y}") not in have for e in eng):
            return y, m
    return divmod(start + 1, 12)


def build(user):
    role = user.role if user.is_authenticated else ""
    staff, client = role in ("partner", "staff"), user.client if role == "client" else None
    s = {**catalogue(), "role": role, "firm": firm_data(bool(role)),
         "holidays": {f"{h.date.year}-{h.date.month}-{h.date.day}": h.name for h in Holiday.objects.all()}}
    exts = Extension.objects.filter(active=True)
    states = [client.state] if client else []
    s["ext"] = [extension_data(e) for e in exts
                if not e.state_list or set(states) & set(e.state_list)]
    if not role:
        return s

    s["me"] = {"name": user.name, "email": user.email, "code": user.code or "", "partner": role == "partner"}
    if staff:
        clients = Client.objects.all()
    else:
        clients = Client.objects.filter(pk=client.pk)
    mine = {} if staff else {"client": client}
    clients = clients.select_related("partner", "manager")
    s["clients"] = [client_data(c) for c in clients]
    people = User.objects.filter(role__in=["partner", "staff"])
    if client:
        people = people.filter(pk__in=[client.manager_id, client.partner_id])
    s["staff"] = {u.code: {"n": u.name, "t": u.title or u.get_role_display().split(" (")[0], "on": u.is_active} for u in people}
    bills = BillDoc.objects.filter(**mine).select_related("client", "against").prefetch_related("lines")
    s["bills"] = [bill_data(b) for b in bills]
    pays = Payment.objects.select_related("invoice", "invoice__client").filter(**({} if staff else {"invoice__client": client}))
    s["payments"] = [{"txn": p.ref, "inv": p.invoice.no, "c": p.invoice.client.code if p.invoice.client else "",
                      "d": p.date.isoformat(), "time": "", "amt": num(p.amount), "tds": num(p.tds), "mode": p.mode,
                      "online": False, "sent": p.notified} for p in pays]
    s["orders"] = [{"no": o.no, "d": o.date.isoformat(), "c": o.client.code, "s": o.service.key, "sn": o.service.name, "plan": o.plan,
                    "fee": num(o.fee), "per": o.per, "bill": o.billing, "term": o.term, "st": o.status,
                    "scope": lines(o.scope), "inv": [i.no for i in o.invoices.all()]}
                   for o in Order.objects.filter(**mine).select_related("client", "service").prefetch_related("invoices")]
    s["tasks"] = [task_data(t) for t in Task.objects.filter(**mine).select_related("client", "assignee", "reviewer")
                  .prefetch_related(Prefetch("comments", Comment.objects.select_related("by")))]
    s["documents"] = [{"id": d.id, "c": d.client.code, "n": d.name, "st": d.status, "f": d.filename, "note": d.note,
                       "at": stamp(d.at)} for d in Document.objects.filter(**mine).select_related("client")]
    certs = Certificate.objects.filter(**mine).select_related("client", "prepared_by", "approved_by")
    if client:
        certs = certs.filter(status="Issued")
    s["certs"] = []
    for c in certs:
        x = {"id": f"C{c.id}", "c": c.client.code, "t": c.kind, "purpose": c.purpose, "asOf": c.as_of.isoformat(),
             "prep": c.prepared_by.code, "st": c.status, "udin": c.udin, "issued": c.issued.isoformat() if c.issued else "",
             "sig": f"CA {c.approved_by.name}" if c.approved_by else "to be signed", "mem": c.approved_by.membership if c.approved_by else ""}
        x.update({"rows": c.rows, "liab": c.liabilities} if c.kind.startswith("Net") else {"years": c.rows})
        s["certs"].append(x)
    if client:
        return s

    # ---------- staff only ----------
    s["extAll"] = [{**extension_data(e), "on": e.active} for e in Extension.objects.all()]
    s["sources"] = [{"n": x.name, "u": x.url, "cov": x.covers, "ok": stamp(x.last_ok), "err": x.last_error}
                    for x in NoticeSource.objects.filter(active=True).order_by("id")]
    s["queries"] = [{"ref": q.ref, "mode": q.mode, "name": q.name, "ph": q.phone, "email": q.email,
                     "svc": q.service.key if q.service else "", "sn": q.service.name if q.service else "", "plan": q.plan,
                     "time": q.call_time, "q": q.text, "ex": q.expert.key, "st": q.status, "at": stamp(q.created),
                     "a": q.assigned.code if q.assigned else "", "c": q.client.code if q.client else "",
                     "replies": [{"by": r.by.name, "at": stamp(r.at), "text": r.text, "mail": r.emailed} for r in q.replies.all()]}
                    for q in Query.objects.select_related("service", "expert", "assigned", "client").prefetch_related("replies__by")[:300]]
    s["engagements"] = [{"id": e.id, "c": e.client.code, "s": e.service, "a": e.assignee.code}
                        for e in Engagement.objects.select_related("client", "assignee")]
    s["monthly"] = list(MONTHLY)
    s["next"] = next_period()
    s["logins"] = [{"id": u.id, "c": u.client.code, "n": u.name, "e": u.email, "on": u.is_active, "set": u.has_usable_password(),
                    "last": stamp(u.last_login)} for u in User.objects.filter(role="client").select_related("client")]
    s["recons"] = []
    for r in BankRecon.objects.select_related("client").prefetch_related("books", "statement"):
        s["recons"].append({
            "id": r.id, "c": r.client.code, "bank": r.bank, "last4": r.last4, "month": r.month.isoformat(),
            "books": num(r.open_books), "open": num(r.open_bank),
            "bk": [{"id": f"B{b.id}", "d": b.date.isoformat(), "party": b.party, "dir": b.direction, "amt": num(b.amount),
                    "ref": b.ref} for b in r.books.all()],
            "st": [{"id": f"S{l.id}", "d": l.date.isoformat(), "nar": l.narration, "dir": l.direction, "amt": num(l.amount),
                    "m": {"b": f"B{l.match_id}", "how": l.how, "sc": l.score, "ok": True} if l.match_id else None}
                   for l in r.statement.all()]})
    return s
