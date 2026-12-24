"""Every button on the live website calls one of these actions."""
import base64
import csv
import datetime as dt
import functools
import io
import json
import re
import secrets
from pathlib import PurePath

from django.conf import settings
from django.contrib.auth import authenticate, login as start_session, logout as end_session
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_POST

from . import billing, ids, outbox, state
from .billing import Bad, day, money
from .duedates import MON, MONTHLY, base_dues, extended, monthly_due, refresh_tasks
from .models import (Attempt, AuditLog, BankRecon, BillDoc, BookEntry, Certificate, Client, Comment, Document, Engagement,
                     Expert, Extension, Firm, LoginCode, Order, Query, QueryReply, Service, StatementLine, Task, User)

ACTIONS = {}
UPLOADS = {".pdf", ".jpg", ".jpeg", ".png", ".xls", ".xlsx", ".csv", ".zip", ".doc", ".docx", ".txt", ".json", ".xml"}


# ---------- plumbing ----------
def action(name, role=""):
    def wrap(fn):
        ACTIONS[name] = (role, fn)
        return fn
    return wrap


def allowed(user, role):
    if not role:
        return True
    if not (user.is_authenticated and user.is_active):
        return False
    return {"any": True, "client": user.role == "client", "staff": user.works_here, "partner": user.role == "partner"}[role]


def ip_of(request):
    # nginx sets X-Real-IP itself; gunicorn is reachable only through nginx
    return request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR") or "127.0.0.1"


def answer(fn):
    """Runs an action in one database transaction and turns problems into a clear message."""
    @functools.wraps(fn)
    def inner(request, *a, **k):
        try:
            with transaction.atomic():
                res = fn(request, *a, **k) or {}
        except Bad as e:
            return JsonResponse({"error": str(e)}, status=400)
        except IntegrityError:
            return JsonResponse({"error": "This is already saved."}, status=400)
        if request.user.is_authenticated or res.pop("reload", False):
            res["state"] = state.build(request.user)
        return JsonResponse(res)
    return inner


@require_POST
@answer
def dispatch(request, name):
    if name not in ACTIONS:
        raise Bad("Unknown action.")
    role, fn = ACTIONS[name]
    if not allowed(request.user, role):
        raise Bad("Please log in again.")
    try:
        data = json.loads(request.body or b"{}")
        assert isinstance(data, dict)
    except (ValueError, AssertionError):
        raise Bad("The request could not be read.")
    return fn(request, data)


def audit(request, what, target="", detail=""):
    who = f"{request.user.name} <{request.user.email}>" if request.user.is_authenticated else "Visitor"
    AuditLog.objects.create(who=who[:200], action=what, target=str(target)[:200], detail=detail, ip=ip_of(request))


def throttle(request, kind, limit, minutes):
    since = timezone.now() - dt.timedelta(minutes=minutes)
    if Attempt.objects.filter(kind=kind, ip=ip_of(request), at__gte=since).count() >= limit:
        raise Bad("Too many tries from this connection. Please wait a few minutes, or call us.")
    with transaction.atomic():
        Attempt.objects.create(kind=kind, ip=ip_of(request))


def text(x, key, label="", limit=5000):
    v = str(x.get(key) or "").strip()
    if label and not v:
        raise Bad(f"{label} is needed.")
    return v[:limit]


def email_of(x, key="email", needed=False):
    v = text(x, key).lower()
    if not v and not needed:
        return ""
    try:
        validate_email(v)
    except ValidationError:
        raise Bad("This email address looks incomplete.")
    return v


def find(model, message="That record no longer exists.", lock=False, **by):
    try:
        qs = model.objects.select_for_update() if lock else model.objects
        obj = qs.filter(**by).first()
    except (ValueError, TypeError):
        obj = None
    if not obj:
        raise Bad(message)
    return obj


def staff_by(code):
    return find(User, "Choose a staff member.", code=code or "-", role__in=["partner", "staff"], is_active=True)


def rows(raw):
    """'Label = 1234' per line, as typed by staff."""
    out = []
    for line in str(raw or "").splitlines():
        if line.strip():
            label, eq, amt = line.rpartition("=")
            if not eq or not label.strip():
                raise Bad(f"Write each line as: name = amount. Check \"{line.strip()[:60]}\".")
            out.append([label.strip()[:150], state.num(money(amt))])
    return out


# ---------- login ----------
@action("login")
def login(request, x):
    throttle(request, "login", 20, 15)
    email = text(x, "email").lower()
    now = timezone.now()
    user = User.objects.select_for_update().filter(email=email).first()
    if user and user.locked_until and user.locked_until > now:
        return {"problem": "Too many wrong tries. This login is locked for 15 minutes."}
    ok = authenticate(request, username=email, password=str(x.get("password") or ""))
    if ok and x.get("admin") and not ok.works_here:
        ok = None
    if not ok:
        if user:
            miss(user)
        return {"problem": "The email or password is not right."}
    send_code(request, ok)
    return {"next": "code"}


def miss(user):
    user.failed += 1
    if user.failed >= 5:
        user.failed, user.locked_until = 0, timezone.now() + dt.timedelta(minutes=15)
    user.save(update_fields=["failed", "locked_until"])


def new_code(user):
    code = f"{secrets.randbelow(10**6):06d}"
    LoginCode.objects.filter(user=user).delete()
    LoginCode.objects.create(user=user, digest=make_password(code), expires=timezone.now() + dt.timedelta(minutes=10))
    return code


def send_code(request, user):
    code = new_code(user)
    outbox.queue(user.email, f"{code} is your Athervin login code",
                 f"Dear {user.name},\n\nYour login code is {code}. It works once, for 10 minutes.\n\n"
                 "If you did not try to log in, change your password. Never share this code; we will not ask for it.", secret=True)
    request.session["login_user"] = user.pk


@action("login/code")
def login_code(request, x):
    throttle(request, "code", 30, 15)
    user = User.objects.select_for_update().filter(pk=request.session.get("login_user"), is_active=True).first()
    code = LoginCode.objects.filter(user=user).first() if user else None
    if not code or code.expires < timezone.now():
        return {"problem": "This code has expired. Please log in again.", "next": "login"}
    if user.locked_until and user.locked_until > timezone.now():
        return {"problem": "Too many wrong tries. This login is locked for 15 minutes.", "next": "login"}
    if not check_password(re.sub(r"\D", "", str(x.get("code") or "")), code.digest):
        code.tries += 1
        code.save()
        miss(user)
        if code.tries >= 5:
            code.delete()
            return {"problem": "Too many wrong codes. Please log in again.", "next": "login"}
        return {"problem": "That code is not right."}
    code.delete()
    user.failed, user.locked_until = 0, None
    user.save(update_fields=["failed", "locked_until"])
    start_session(request, user)
    audit(request, "Logged in")
    return {"next": "staff" if user.works_here else "portal", "csrf": request.META.get("CSRF_COOKIE", "")}


@action("logout", "any")
def logout(request, x):
    end_session(request)
    return {"reload": True}


def invite(user, new=True):
    link = f"{settings.SITE_URL}/#setpw-{urlsafe_base64_encode(force_bytes(user.pk))}-{default_token_generator.make_token(user)}"
    hello = "Your Athervin account is ready. Choose a password to start:" if new else "Choose a new password here:"
    outbox.queue(user.email, "Set your Athervin password", f"Dear {user.name},\n\n{hello}\n\n{link}\n\n"
                 "The link works once, for 3 days. If you did not expect this, you can ignore it.", secret=True)


@action("forgot")
def forgot(request, x):
    throttle(request, "forgot", 5, 60)
    user = User.objects.filter(email=text(x, "email").lower(), is_active=True).first()
    if user:
        invite(user, new=False)
    return {}


@action("password")
def password(request, x):
    throttle(request, "setpw", 20, 60)
    uid, _, token = text(x, "link").partition("-")
    try:
        user = User.objects.filter(pk=urlsafe_base64_decode(uid).decode(), is_active=True).first()
    except (ValueError, UnicodeDecodeError):
        user = None
    if not user or not default_token_generator.check_token(user, token):
        raise Bad("This link has expired or was already used. Ask for a new one with \"Forgot password\".")
    pw = str(x.get("password") or "")
    try:
        validate_password(pw, user)
    except ValidationError as e:
        raise Bad(" ".join(e.messages))
    user.set_password(pw)
    user.failed, user.locked_until = 0, None
    user.save()
    return {"admin": user.works_here}


# ---------- public: queries ----------
@action("query")
def query(request, x):
    if text(x, "website"):  # hidden field that only robots fill in
        return {"ref": "Q/0"}
    throttle(request, "query", 8, 60)
    mode = "ask" if x.get("mode") == "ask" else "talk"
    phone, email = ids.mobile(text(x, "phone")), email_of(x, needed=mode == "ask")
    if not phone:
        raise Bad("Enter a 10-digit Indian mobile number.")
    q = text(x, "q", "Your question" if mode == "ask" else "", 4000)
    expert = find(Expert, "Choose an expert.", key=text(x, "expert"))
    service = Service.objects.filter(key=text(x, "svc")).first()
    client = request.user.client if request.user.is_authenticated and request.user.role == "client" else None
    row = Query.objects.create(ref=billing.query_ref(), mode=mode, name=text(x, "name", "Your name", 100), phone=phone, email=email,
                               service=service, plan=text(x, "plan", limit=80), call_time=text(x, "time", limit=30) if mode == "talk" else "",
                               text=q, expert=expert, client=client)
    firm = Firm.get()
    detail = "\n".join(f"{k}: {v}" for k, v in [
        ("Reference", row.ref), ("Name", row.name), ("Mobile", phone), ("Email", email), ("Client", client and client.name),
        ("Service", service and service.name), ("Plan", row.plan), ("Best time to call", row.call_time), ("Message", q)] if v)
    outbox.queue(expert.emails.split(",") if expert.emails.strip() else firm.hello_email,
                 f"{'Question' if mode == 'ask' else 'Call back'} {row.ref}: {service.name if service else expert.name}",
                 f"{detail}\n\nOpen it in Admin: {settings.SITE_URL}/#staff-queries")
    if email:
        promise = ("will reply to this address within two working days" if mode == "ask"
                   else "will call you within one working day")
        outbox.queue(email, f"We have received your request, {row.ref}",
                     f"Dear {row.name},\n\nThank you for contacting {firm.name}. Our {expert.name.lower()} {promise}.\n\n{detail}\n\n"
                     f"Regards,\n{firm.name}\n{firm.phone}")
    return {"ref": row.ref}


@action("query/update", "staff")
def query_update(request, x):
    q = find(Query, ref=x.get("ref"))
    if x.get("st") in dict(Query.STATUS):
        q.status = x["st"]
    if "a" in x:
        q.assigned = staff_by(x["a"]) if x["a"] else None
        if q.assigned and q.assigned != request.user:
            outbox.queue(q.assigned.email, f"Query {q.ref} is assigned to you", f"From {q.name}, {q.phone}.\n\n{q.text}\n\n{settings.SITE_URL}/#staff-queries")
    q.save()
    audit(request, "Query updated", q.ref, f"{q.status}, {q.assigned or 'not assigned'}")


@action("query/reply", "staff")
def query_reply(request, x):
    q, msg = find(Query, ref=x.get("ref")), text(x, "text", "Your reply")
    mail = bool(x.get("mail"))
    if mail and not q.email:
        raise Bad("No email was given with this query. Save it as a call note instead.")
    QueryReply.objects.create(query=q, by=request.user, text=msg, emailed=mail)
    if mail:
        firm = Firm.get()
        outbox.queue(q.email, f"Reply to your question {q.ref}", f"Dear {q.name},\n\n{msg}\n\nRegards,\n{request.user.name}\n{firm.name}\n{firm.phone}")
    q.assigned = q.assigned or request.user
    q.status = "Answered" if mail else "In progress"
    q.save()
    audit(request, "Query answered" if mail else "Query note added", q.ref)


# ---------- clients ----------
@action("client/new", "staff")
def client_new(request, x):
    pan, gst, reg = (text(x, k).upper() for k in ("pan", "gst", "id"))
    problem = ids.client_errors(text(x, "e"), pan, gst, reg)
    if problem:
        raise Bad(problem)
    if Client.objects.filter(pan=pan, gstin=gst).exists():
        raise Bad("A client with this PAN and GSTIN is already saved.")
    phone = ids.mobile(text(x, "ph"))
    if text(x, "ph") and not phone:
        raise Bad("Enter a 10-digit Indian mobile number.")
    st = gst[:2] or text(x, "pos")
    if st not in ids.STATES:
        raise Bad("Choose the state.")
    name = text(x, "n", "Legal name", 200)
    base = "".join(w[0] for w in re.findall(r"[A-Za-z0-9]+", name))[:3].upper().ljust(3, "X")
    code, n = base, 1
    while Client.objects.filter(code=code).exists():
        n += 1
        code = f"{base}{n}"
    c = Client.objects.create(code=code, name=name, entity=x["e"], pan=pan, gstin=gst, reg_id=reg, address=text(x, "addr", limit=300),
                              state=st, email=email_of(x), phone=phone, manager=staff_by(x.get("m")),
                              partner=User.objects.filter(role="partner", is_active=True, sample=False).first())
    audit(request, "Client added", c.name)
    return {"code": c.code}


@action("client/save", "staff")
def client_save(request, x):
    c = find(Client, code=x.get("c"))
    phone = ids.mobile(text(x, "ph"))
    if text(x, "ph") and not phone:
        raise Bad("Enter a 10-digit Indian mobile number.")
    c.address, c.email, c.phone, c.manager = text(x, "addr", limit=300), email_of(x), phone, staff_by(x.get("m"))
    c.save()
    audit(request, "Client details changed", c.name)


@action("client/login", "staff")
def client_login(request, x):
    """Gives a client a login, or sends the password link again."""
    c, email = find(Client, code=x.get("c")), email_of(x, needed=True)
    user = User.objects.filter(email=email).first()
    if user and user.client_id != c.pk:
        raise Bad("This email already has a login elsewhere. Use another email.")
    new = not user
    user = user or User.objects.create_user(email, name=text(x, "name", "Contact name", 100), role="client", client=c)
    user.is_active = True
    user.save()
    invite(user, new=not user.has_usable_password())
    audit(request, "Client login created" if new else "Password link sent", c.name, email)


@action("client/login/off", "staff")
def client_login_off(request, x):
    u = find(User, pk=x.get("id"), role="client")
    u.is_active = not u.is_active
    u.save()
    audit(request, "Client login turned " + ("on" if u.is_active else "off"), u.email)


@action("engagement", "staff")
def engagement(request, x):
    if x.get("del"):
        e = find(Engagement, pk=x["del"])
        audit(request, "Monthly work removed", e.client.name, e.service)
        e.delete()
        return
    if x.get("s") not in MONTHLY:
        raise Bad("Choose the monthly work.")
    c = find(Client, code=x.get("c"))
    Engagement.objects.create(client=c, service=x["s"], assignee=staff_by(x.get("a")))
    audit(request, "Monthly work added", c.name, x["s"])


# ---------- tasks ----------
@action("task/month", "staff")
def task_month(request, x):
    y, m = state.next_period()
    made = 0
    for e in Engagement.objects.select_related("client", "assignee"):
        got = monthly_due(e.service, y, m)
        if not got:
            continue
        due, title = got
        _, new = Task.objects.get_or_create(
            client=e.client, service=e.service, period=f"{MON[m]} {y}",
            defaults={"due": extended(e.client, title, due) if title else due, "rule_title": title, "rule_due": due if title else None,
                      "assignee": e.assignee, "reviewer": e.client.manager or request.user})
        made += new
    audit(request, "Monthly tasks created", f"{MON[m]} {y}", str(made))
    return {"made": made, "month": f"{MON[m]} {y}"}


@action("task/new", "staff")
def task_new(request, x):
    c = find(Client, "Choose the client.", code=x.get("c"))
    title, rule_due = "", None
    if x.get("rule"):  # "2026-12-20|GSTR-3B for Nov"
        date, _, title = text(x, "rule").partition("|")
        rule_due = day(date)
        if not any(b["t"] == title and b["d"] == rule_due.day for b in base_dues(rule_due.year, rule_due.month - 1)):
            raise Bad("Choose the filing again.")
        due = extended(c, title, rule_due)
    else:
        due = day(x.get("due"), "Due date")
    t = Task.objects.create(client=c, service=text(x, "s", "The work", 120), period=text(x, "per", "The period", 40), due=due,
                            rule_title=title, rule_due=rule_due, assignee=staff_by(x.get("a")), reviewer=staff_by(x.get("r")))
    audit(request, "Task created", f"{c.name}: {t}")
    return {"id": t.id}


def tell_client(client, subject, body):
    if client.email:
        firm = Firm.get()
        outbox.queue(client.email, subject, f"Dear {client.name},\n\n{body}\n\nOpen your portal: {settings.SITE_URL}/#portal\n\nRegards,\n{firm.name}")


@action("task/save", "staff")
def task_save(request, x):
    t = find(Task, pk=x.get("id"), lock=True)
    before = t.status
    if "a" in x:
        t.assignee, t.reviewer = staff_by(x["a"]), staff_by(x.get("r"))
    if "sum" in x:
        new = rows(x["sum"])
        if new != t.summary:
            t.summary = new
            t.approved_at, t.approved_by = None, ""  # changed figures need a fresh approval
            if t.status in ("In review", "Filed"):
                raise Bad("The client has already approved these figures. Move the task back to Client approval first.")
    if "ref" in x:
        t.reference = text(x, "ref", limit=60)
    st = x.get("st") or t.status
    if x.get("next"):
        st = Task.STATUS[min(Task.STATUS.index(t.status) + 1, len(Task.STATUS) - 1)]
    if st not in Task.STATUS:
        raise Bad("Choose a status.")
    at, to = Task.STATUS.index(t.status), Task.STATUS.index(st)
    if text(x, "offline"):
        t.approved_at, t.approved_by = timezone.now(), f"Recorded by {request.user.name}: {text(x, 'offline')}"[:200]
    if to > at:
        if st == "Client approval" and not t.summary:
            raise Bad("Open the task and add the figures the client has to approve.")
        # nothing statutory is filed without the client's approval
        if to > Task.STATUS.index("Client approval") and (t.summary or t.rule_title) and not t.approved_at:
            raise Bad("The client has not approved this yet. Send it for approval, or open the task and record approval given by phone or email.")
        if st == "Filed" and not t.reference:
            raise Bad("Open the task and enter the acknowledgement number.")
    if to <= Task.STATUS.index("In progress") and to < at:
        t.approved_at, t.approved_by = None, ""
    t.status = st
    t.save()
    if st != before:
        if st == "Client approval":
            tell_client(t.client, f"Please approve: {t}", f"{t.service} for {t.period} is ready. Please check the figures and approve them, so that we can file by {t.due:%d %b %Y}.")
        elif st == "Waiting for documents":
            tell_client(t.client, f"Documents needed: {t}", f"We need your documents for {t.service}, {t.period}. The due date is {t.due:%d %b %Y}.")
        elif st == "Filed":
            tell_client(t.client, f"Filed: {t}", f"{t.service} for {t.period} is done.\nAcknowledgement: {t.reference}")
    audit(request, "Task changed", f"{t.client.name}: {t}", f"{before} to {st}")
    return {"st": st}


@action("task/approve", "client")
def task_approve(request, x):
    t = find(Task, pk=x.get("id"), client=request.user.client, status="Client approval", lock=True)
    if [[a, b] for a, b in t.summary] != x.get("sum"):
        raise Bad("The figures have changed since you opened this page. Please check them again.")
    t.approved_at, t.approved_by, t.status = timezone.now(), f"{request.user.name} <{request.user.email}>"[:200], "In review"
    t.save()
    audit(request, "Client approved figures", str(t), json.dumps(t.summary))
    outbox.queue(t.assignee.email, f"Approved: {t.client.name}, {t}", f"{request.user.name} approved the figures.\n\n{settings.SITE_URL}/#staff-task-{t.id}")


@action("task/comment", "any")
def task_comment(request, x):
    who = {} if request.user.works_here else {"client": request.user.client}
    t, msg = find(Task, pk=x.get("id"), **who), text(x, "text", "Your message", 2000)
    Comment.objects.create(task=t, by=request.user, text=msg)
    if request.user.role == "client":
        people = {t.assignee.email, (t.client.manager or t.reviewer).email}
        outbox.queue(sorted(people), f"{t.client.name} asked about {t}", f"{msg}\n\n{settings.SITE_URL}/#staff-task-{t.id}")
    else:
        tell_client(t.client, f"Message about {t}", msg)


# ---------- documents ----------
@action("document/ask", "staff")
def document_ask(request, x):
    c = find(Client, code=x.get("c"))
    names = [n.strip()[:200] for n in text(x, "names", "The document name").splitlines() if n.strip()]
    for n in names:
        Document.objects.create(client=c, name=n)
    tell_client(c, "Documents needed", "Please upload these in your client portal:\n\n" + "\n".join("- " + n for n in names))
    audit(request, "Documents requested", c.name, ", ".join(names))


@action("document/check", "staff")
def document_check(request, x):
    d = find(Document, pk=x.get("id"), status="Uploaded")
    if x.get("ok"):
        d.status, d.note = "Accepted", ""
    else:
        d.status, d.note = "Requested", text(x, "note", "What is wrong", 300)
        tell_client(d.client, f"Please upload again: {d.name}", f"We could not use the file for \"{d.name}\".\nReason: {d.note}")
    d.save()
    audit(request, "Document " + ("accepted" if x.get("ok") else "sent back"), d.client.name, d.name)


@require_POST
@answer
def upload(request):
    u, f = request.user, request.FILES.get("file")
    if not allowed(u, "any"):
        raise Bad("Please log in again.")
    if not f:
        raise Bad("Choose a file.")
    if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise Bad(f"The file is larger than {settings.MAX_UPLOAD_MB} MB.")
    name = re.sub(r"[^\w .()&,-]", "_", PurePath(f.name).name)[-150:]
    if PurePath(name).suffix.lower() not in UPLOADS:
        raise Bad("This file type is not accepted. Use PDF, Excel, CSV, Word, an image or a ZIP file.")
    if u.role == "client":
        d = find(Document, pk=request.POST.get("id"), client=u.client, status__in=["Requested", "Uploaded"])
        d.status, d.note = "Uploaded", ""
    else:
        c = find(Client, code=request.POST.get("c"))
        d = Document(client=c, name=(request.POST.get("name") or name)[:200], status="From us")
    old = d.file.name
    d.token, d.filename = secrets.token_urlsafe(24), name
    d.file.save(name, f, save=False)
    d.save()
    if old:
        storage = d.file.storage
        transaction.on_commit(lambda: storage.delete(old))
    if u.role == "client" and u.client.manager:
        outbox.queue(u.client.manager.email, f"{u.client.name} uploaded: {d.name}", f"{name}\n\n{settings.SITE_URL}/#staff-client-{u.client.code}")
    elif u.works_here:
        tell_client(d.client, f"New document: {d.name}", f"\"{d.name}\" is ready to download in your client portal.")
    audit(request, "Document uploaded", d.client.name, f"{d.name}: {name}")
    return {}


# ---------- orders ----------
@action("order/new", "staff")
def order_new(request, x):
    c, s = find(Client, "Choose the client.", code=x.get("c")), find(Service, "Choose the service.", key=x.get("s"))
    if x.get("per") not in ("one-time", "month", "quarter", "year"):
        raise Bad("Choose how it is billed.")
    fee = money(x.get("fee"), "Fee")
    if fee <= 0:
        raise Bad("Enter the fee.")
    today = timezone.localdate()
    o = Order.objects.create(no=billing.next_no(Order, "no", "ORD", today), date=today, client=c, service=s, plan=text(x, "plan", "Plan", 80), fee=fee,
                             per=x["per"], billing=text(x, "bill", "Billing", 200), term=text(x, "term", "Period covered", 100),
                             scope=text(x, "scope", "What is included"))
    if x.get("query"):
        Query.objects.filter(ref=x["query"]).update(client=c, status="Closed")
    tell_client(c, f"Order {o.no} confirmed", f"Thank you. Your order for {s.name} ({o.plan}) is confirmed.\nFee: Rs. {fee:,.2f} + GST\n\nThe order PDF is in your client portal.")
    audit(request, "Order created", o.no, c.name)
    return {"no": o.no}


@action("order/status", "staff")
def order_status(request, x):
    o = find(Order, no=x.get("no"))
    if x.get("st") not in dict(Order.STATUS):
        raise Bad("Choose a status.")
    o.status = x["st"]
    o.save()
    audit(request, "Order changed", o.no, o.status)


# ---------- billing ----------
@action("bill/new", "staff")
def bill_new(request, x):
    b = billing.new_credit_note(request.user, x) if x.get("t") == "CN" else billing.new_invoice(request.user, x)
    audit(request, b.get_kind_display() + " issued", b.no, f"{b.name}, {b.total}")
    return {"no": b.no}


@action("bill/send", "staff")
def bill_send(request, x):
    b = find(BillDoc, no=x.get("no"))
    if not b.email:
        raise Bad("This customer has no email address. Download the PDF and send it yourself.")
    try:
        pdf = base64.b64decode(str(x.get("pdf") or ""), validate=True)
    except ValueError:
        pdf = b""
    if not pdf.startswith(b"%PDF-") or len(pdf) > 2_000_000:
        raise Bad("The PDF could not be prepared. Refresh the page and try again.")
    firm = Firm.get()
    label = "tax invoice" if b.kind == "INV" else "credit note"
    pay = f"Amount due: Rs. {billing.due(b):,.2f}\n\nPay to: {firm.bank}\nPlease quote the invoice number.\n\n" if b.kind == "INV" else ""
    outbox.queue(b.email, f"{b.get_kind_display()} {b.no} from {firm.name}",
                 f"Dear {b.name},\n\nPlease find attached {label} {b.no} dated {b.date:%d %b %Y} for Rs. {b.total:,.2f}.\n\n{pay}Regards,\n{firm.name}\n{firm.phone}",
                 attachment=pdf, name=b.no.replace("/", "-") + ".pdf")
    audit(request, "Invoice emailed", b.no, b.email)
    return {"to": b.email}


@action("payment/new", "staff")
def payment_new(request, x):
    p = billing.record_payment(request.user, x)
    if x.get("mail") and p.invoice.email:
        firm = Firm.get()
        outbox.queue(p.invoice.email, f"Payment received for invoice {p.invoice.no}",
                     f"Dear {p.invoice.name},\n\nWe have received your payment. Thank you.\n\nInvoice: {p.invoice.no}\nAmount: Rs. {p.amount:,.2f}\n"
                     f"Date: {p.date:%d %b %Y}\nReference: {p.ref}\nBalance due: Rs. {billing.due(p.invoice):,.2f}\n\nRegards,\n{firm.name}")
        p.notified = True
        p.save()
    audit(request, "Payment recorded", p.invoice.no, f"{p.amount} + TDS {p.tds}, {p.ref}")


# ---------- bank reconciliation ----------
def read_csv(raw, what, month):
    """Rows of a bank statement or books export. Finds the columns by their headings."""
    table = list(csv.reader(io.StringIO(str(raw or "").lstrip("\ufeff"))))
    keys = {"date": r"date", "text": r"narration|description|particulars|party|details", "ref": r"ref|chq|cheque|utr|voucher",
            "out": r"withdraw|debit|payment|paid|\bdr\b", "in": r"deposit|credit|receipt|received|\bcr\b"}
    for i, head in enumerate(table[:30]):
        cols = {}
        for j, h in enumerate(head):
            for k, pat in keys.items():
                if k not in cols and re.search(pat, h.lower()):
                    cols[k] = j
                    break
        if {"date", "text", "out", "in"} <= set(cols):
            break
    else:
        raise Bad(f"{what}: the first row must have the headings Date, Narration, Withdrawal and Deposit.")
    out = []
    for n, r in enumerate(table[i + 1:], i + 2):
        cell = lambda k: r[cols[k]].strip() if k in cols and cols[k] < len(r) else ""
        date = None
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%d.%m.%Y"):
            try:
                date = dt.datetime.strptime(cell("date"), fmt).date()
                break
            except ValueError:
                pass
        if not date:
            if cell("date") and (cell("out") or cell("in")):
                raise Bad(f"{what}, row {n}: the date \"{cell('date')[:20]}\" could not be read. Use DD/MM/YYYY.")
            continue
        if (date.year, date.month) != (month.year, month.month):
            raise Bad(f"{what}, row {n}: {date:%d %b %Y} is outside {month:%B %Y}.")
        w, d = money(cell("out"), f"{what}, row {n}"), money(cell("in"), f"{what}, row {n}")
        if w and d or w < 0 or d < 0:
            raise Bad(f"{what}, row {n}: fill in either the withdrawal or the deposit.")
        if w or d:
            out.append((date, cell("text"), cell("ref"), "out" if w else "in", w or d))
    if not out:
        raise Bad(f"{what}: no entries were found.")
    return out


@action("recon/new", "staff")
def recon_new(request, x):
    c = find(Client, "Choose the client.", code=x.get("c"))
    month = day(f"{text(x, 'month')}-01", "Month")
    last4 = text(x, "last4")
    if not re.fullmatch(r"\d{4}", last4):
        raise Bad("Enter the last 4 digits of the account number.")
    st, bk = read_csv(x.get("statement"), "Bank statement", month), read_csv(x.get("book"), "Bank book", month)
    r = BankRecon.objects.create(client=c, bank=text(x, "bank", "Bank name", 80), last4=last4, month=month,
                                 open_books=money(x.get("books"), "Opening balance in books"), open_bank=money(x.get("open"), "Opening balance in bank"))
    StatementLine.objects.bulk_create([StatementLine(recon=r, date=d, narration=(n + (f" {ref}" if ref and ref not in n else ""))[:300], direction=w, amount=a) for d, n, ref, w, a in st])
    BookEntry.objects.bulk_create([BookEntry(recon=r, date=d, party=n[:200], ref=ref[:60], direction=w, amount=a) for d, n, ref, w, a in bk])
    audit(request, "Bank statement imported", c.name, f"{month:%b %Y}, {len(st)} lines")
    return {"id": r.id}


@action("recon/confirm", "staff")
def recon_confirm(request, x):
    r = find(BankRecon, pk=x.get("id"))
    for p in x.get("pairs") or []:
        s = find(StatementLine, pk=str(p.get("s"))[1:], recon=r, match=None)
        b = find(BookEntry, pk=str(p.get("b"))[1:], recon=r)
        if (s.amount, s.direction) != (b.amount, b.direction) or StatementLine.objects.filter(match=b).exists():
            raise Bad("One of these matches is no longer possible. Run auto-match again.")
        s.match, s.how, s.score = b, text(p, "how", limit=80), min(100, int(p.get("sc") or 0))
        s.save()
    audit(request, "Bank matches confirmed", r.client.name, f"{r.month:%b %Y}: {len(x.get('pairs') or [])}")


@action("recon/undo", "staff")
def recon_undo(request, x):
    s = find(StatementLine, pk=str(x.get("s"))[1:])
    s.match, s.how, s.score = None, "", 0
    s.save()
    audit(request, "Bank match undone", s.recon.client.name, s.narration)


@action("recon/voucher", "staff")
def recon_voucher(request, x):
    s = find(StatementLine, pk=str(x.get("s"))[1:], match=None)
    s.match = BookEntry.objects.create(recon=s.recon, date=s.date, party=text(x, "party", "What this entry is", 200), direction=s.direction, amount=s.amount)
    s.how, s.score = "Voucher created from statement line", 100
    s.save()
    audit(request, "Voucher created from bank line", s.recon.client.name, f"{s.narration}, {s.amount}")


# ---------- certificates ----------
@action("cert/new", "staff")
def cert_new(request, x):
    c = find(Client, "Choose the client.", code=x.get("c"))
    if x.get("t") not in dict(Certificate.KINDS):
        raise Bad("Choose the certificate.")
    r, liab = rows(x.get("rows")), rows(x.get("liab"))
    if not r:
        raise Bad("Add the figures, one per line.")
    cert = Certificate.objects.create(client=c, kind=x["t"], purpose=text(x, "purpose", "Purpose", 200), as_of=day(x.get("asOf"), "As at date"),
                                      rows=r, liabilities=liab, prepared_by=request.user)
    audit(request, "Certificate drafted", c.name, cert.kind)
    return {"id": f"C{cert.id}"}


@action("cert/approve", "partner")
def cert_approve(request, x):
    c = find(Certificate, pk=str(x.get("id"))[1:], status="In review", lock=True)
    if c.prepared_by_id == request.user.pk:
        raise Bad("The person who prepared a certificate cannot approve it.")
    if not request.user.membership:
        raise Bad("Add your ICAI membership number to your login in Settings first.")
    c.status, c.approved_by = "Approved", request.user
    c.save()
    audit(request, "Certificate approved", c.client.name, c.kind)


@action("cert/issue", "partner")
def cert_issue(request, x):
    c = find(Certificate, pk=str(x.get("id"))[1:], status="Approved", lock=True)
    udin = text(x, "udin").upper()
    if not ids.udin_ok(udin):
        raise Bad("UDIN is 18 characters: year, 6-digit membership number, 10 letters or digits.")
    if udin[2:8] != c.approved_by.membership.zfill(6):
        raise Bad("The membership number inside this UDIN is not the approving partner's.")
    if Certificate.objects.filter(udin=udin).exists():
        raise Bad("This UDIN is already used on another certificate.")
    c.udin, c.status, c.issued = udin, "Issued", timezone.localdate()
    c.save()
    tell_client(c.client, f"{c.kind} issued", f"Your {c.kind.lower()} is ready to download.\nUDIN: {udin}")
    audit(request, "Certificate issued", c.client.name, udin)


# ---------- due dates ----------
@action("extension/undo", "staff")
def extension_undo(request, x):
    e = find(Extension, pk=x.get("id"))
    e.active = not e.active
    e.save()
    refresh_tasks(e.filing, e.old_due)
    audit(request, "Extension " + ("put back" if e.active else "undone"), e.filing, f"{e.old_due} to {e.new_due}")
