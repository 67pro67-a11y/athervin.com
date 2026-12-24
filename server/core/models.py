from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from . import ids

SAMPLE_GSTIN = "27AAZFA4821K1ZX"
STATE_CHOICES = [(k, f"{k} · {v}") for k, v in ids.STATES.items()]
PER = [("one-time", "One-time"), ("month", "Per month"), ("quarter", "Per quarter"), ("year", "Per year")]


def lines(text):
    return [x.strip() for x in (text or "").splitlines() if x.strip()]


# ---------- Firm and people ----------
class Firm(models.Model):
    """One row: the firm's own details, printed on invoices and shown on the website."""
    name = models.CharField(max_length=120, default="Athervin")
    address = models.CharField(max_length=300)
    city = models.CharField(max_length=60)
    state = models.CharField(max_length=2, choices=STATE_CHOICES)
    pan = models.CharField("PAN", max_length=10)
    gstin = models.CharField("GSTIN", max_length=15)
    email = models.EmailField("Accounts email", help_text="Printed on invoices")
    hello_email = models.EmailField("Contact email", help_text="Shown on the website. Also gets queries when no expert email is set")
    phone = models.CharField(max_length=30)
    bank = models.CharField("Bank details", max_length=300, help_text="Printed on invoices under Pay to")
    frn = models.CharField("Firm registration no. (ICAI)", max_length=20, blank=True)
    ready = models.BooleanField("These are the firm's real details", default=False,
                                help_text="Invoices to real clients are blocked until this is ticked")

    class Meta:
        verbose_name = verbose_name_plural = "firm details"

    def __str__(self):
        return self.name

    def clean(self):
        self.pan, self.gstin = self.pan.upper().strip(), self.gstin.upper().strip()
        if not ids.gstin_ok(self.gstin):
            raise ValidationError({"gstin": "This GSTIN is not valid. Check it against your certificate."})
        if self.gstin[2:12] != self.pan or self.gstin[:2] != self.state:
            raise ValidationError({"gstin": "The GSTIN does not match the PAN or the state."})
        if self.ready and self.gstin == SAMPLE_GSTIN:
            raise ValidationError({"ready": "This is still the sample GSTIN. Enter your own details first."})

    @classmethod
    def get(cls):
        return cls.objects.get(pk=1)


class Client(models.Model):
    ENTITY = [(e, e) for e in ids.PAN_LETTER]
    code = models.CharField(max_length=8, unique=True)
    name = models.CharField(max_length=200)
    entity = models.CharField(max_length=30, choices=ENTITY)
    pan = models.CharField("PAN", max_length=10)
    gstin = models.CharField("GSTIN", max_length=15, blank=True)
    reg_id = models.CharField("CIN or LLPIN", max_length=21, blank=True)
    address = models.CharField(max_length=300, blank=True)
    state = models.CharField(max_length=2, choices=STATE_CHOICES)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=15, blank=True)
    partner = models.ForeignKey("User", models.PROTECT, null=True, blank=True, related_name="+")
    manager = models.ForeignKey("User", models.PROTECT, null=True, blank=True, related_name="+")
    sample = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password) if password else user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        return self.create_user(email, password, **{"role": "partner", **extra})


class User(AbstractBaseUser, PermissionsMixin):
    ROLES = [("partner", "Partner (full access and settings)"), ("staff", "Staff"), ("client", "Client")]
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=10, choices=ROLES)
    code = models.CharField("Initials", max_length=4, unique=True, null=True, blank=True, help_text="Staff only, for example AR")
    title = models.CharField("Designation", max_length=60, blank=True, help_text="For example Manager")
    membership = models.CharField("ICAI membership no.", max_length=10, blank=True)
    client = models.ForeignKey(Client, models.CASCADE, null=True, blank=True, related_name="users", help_text="Client logins only")
    is_active = models.BooleanField("Can log in", default=True)
    is_staff = models.BooleanField(default=False, editable=False)
    failed = models.PositiveSmallIntegerField(default=0, editable=False)
    locked_until = models.DateTimeField(null=True, blank=True)
    sample = models.BooleanField(default=False, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        ordering = ["name"]
        verbose_name = "login"

    def __str__(self):
        return self.name

    @property
    def works_here(self):
        return self.role in ("partner", "staff")

    def clean(self):
        self.email = self.email.strip().lower()
        self.code = (self.code or "").strip().upper() or None
        if self.works_here and not self.code:
            raise ValidationError({"code": "Staff need initials."})
        if self.role == "client" and not self.client:
            raise ValidationError({"client": "Choose which client this login belongs to."})
        if self.works_here and self.client:
            raise ValidationError({"client": "Staff logins do not belong to a client."})

    def save(self, *args, **kwargs):
        self.is_staff, self.is_superuser = self.works_here, self.role == "partner"
        super().save(*args, **kwargs)


class LoginCode(models.Model):
    user = models.ForeignKey(User, models.CASCADE)
    digest = models.CharField(max_length=128)
    tries = models.PositiveSmallIntegerField(default=0)
    expires = models.DateTimeField()


class Attempt(models.Model):
    """Counts requests per address so that forms and logins cannot be flooded."""
    kind = models.CharField(max_length=12)
    ip = models.GenericIPAddressField()
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["kind", "ip", "at"])]


# ---------- Catalogue ----------
class Expert(models.Model):
    key = models.SlugField(unique=True)
    name = models.CharField(max_length=60)
    initials = models.CharField(max_length=3)
    hue = models.PositiveSmallIntegerField(default=215)
    description = models.CharField(max_length=200)
    emails = models.CharField("Send queries to", max_length=300, blank=True,
                              help_text="Work emails, separated by commas. Empty means the firm's contact email")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        verbose_name = "expert team"

    def __str__(self):
        return self.name


class ServiceGroup(models.Model):
    key = models.SlugField(unique=True)
    name = models.CharField(max_length=60)
    blurb = models.CharField(max_length=200)
    description = models.TextField()
    expert = models.ForeignKey(Expert, models.PROTECT)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


class Service(models.Model):
    key = models.SlugField(unique=True, help_text="Used in the page address. Do not change it later")
    group = models.ForeignKey(ServiceGroup, models.PROTECT, related_name="services")
    name = models.CharField(max_length=120)
    blurb = models.CharField(max_length=250)
    description = models.TextField()
    price = models.PositiveIntegerField("Price from (₹, before GST)")
    per = models.CharField("Billed", max_length=10, choices=PER)
    govt_fee = models.BooleanField("Government fee extra", default=False)
    documents = models.TextField(blank=True, help_text="One document per line")
    steps = models.JSONField(blank=True, default=list, help_text='List of [step, timing, what the client receives]')
    expert = models.ForeignKey(Expert, models.PROTECT, null=True, blank=True, help_text="Only if different from the group's expert")
    active = models.BooleanField("Show on the website", default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["group__order", "order"]

    def __str__(self):
        return self.name


class Plan(models.Model):
    service = models.ForeignKey(Service, models.CASCADE, related_name="plans")
    name = models.CharField(max_length=80)
    price = models.PositiveIntegerField("Price (₹, before GST)")
    per = models.CharField("Billed", max_length=10, choices=PER)
    featured = models.BooleanField("Most chosen", default=False)
    items = models.TextField(help_text="One point per line")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


# ---------- Queries and orders ----------
class Query(models.Model):
    STATUS = [(s, s) for s in ("New", "In progress", "Answered", "Closed")]
    ref = models.CharField(max_length=20, unique=True)
    mode = models.CharField(max_length=4, choices=[("talk", "Call back"), ("ask", "Question")])
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=10)
    email = models.EmailField(blank=True)
    service = models.ForeignKey(Service, models.SET_NULL, null=True, blank=True)
    plan = models.CharField(max_length=80, blank=True)
    call_time = models.CharField(max_length=30, blank=True)
    text = models.TextField(blank=True)
    expert = models.ForeignKey(Expert, models.PROTECT)
    client = models.ForeignKey(Client, models.SET_NULL, null=True, blank=True)
    assigned = models.ForeignKey(User, models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS, default="New")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]
        verbose_name_plural = "queries"

    def __str__(self):
        return self.ref


class QueryReply(models.Model):
    query = models.ForeignKey(Query, models.CASCADE, related_name="replies")
    by = models.ForeignKey(User, models.PROTECT)
    text = models.TextField()
    emailed = models.BooleanField(default=False)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at"]


class Order(models.Model):
    STATUS = [(s, s) for s in ("Confirmed", "Active", "In progress", "Completed", "Cancelled")]
    no = models.CharField(max_length=20, unique=True)
    date = models.DateField()
    client = models.ForeignKey(Client, models.PROTECT, related_name="orders")
    service = models.ForeignKey(Service, models.PROTECT, related_name="orders")
    plan = models.CharField(max_length=80)
    fee = models.DecimalField(max_digits=12, decimal_places=2)
    per = models.CharField(max_length=10, choices=PER)
    billing = models.CharField(max_length=200)
    term = models.CharField(max_length=100)
    scope = models.TextField()
    status = models.CharField(max_length=12, choices=STATUS, default="Confirmed")

    class Meta:
        ordering = ["-date", "-no"]

    def __str__(self):
        return self.no


# ---------- Work ----------
class Engagement(models.Model):
    """Monthly work for a client; "Create tasks" makes one task per row per month."""
    client = models.ForeignKey(Client, models.CASCADE, related_name="engagements")
    service = models.CharField(max_length=60)
    assignee = models.ForeignKey(User, models.PROTECT)

    class Meta:
        unique_together = [("client", "service")]


class Task(models.Model):
    STATUS = ["Open", "Waiting for documents", "In progress", "Client approval", "In review", "Filed"]
    client = models.ForeignKey(Client, models.CASCADE, related_name="tasks")
    service = models.CharField(max_length=120)
    period = models.CharField(max_length=40)
    due = models.DateField()
    rule_title = models.CharField(max_length=120, blank=True)  # statutory due date this task follows
    rule_due = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=24, choices=[(s, s) for s in STATUS], default="Open")
    assignee = models.ForeignKey(User, models.PROTECT, related_name="+")
    reviewer = models.ForeignKey(User, models.PROTECT, related_name="+")
    summary = models.JSONField(default=list, blank=True)  # [[label, amount]] shown to the client
    reference = models.CharField(max_length=60, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.CharField(max_length=200, blank=True)
    reminded = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["due", "id"]
        constraints = [models.UniqueConstraint(fields=["client", "service", "period"], name="one_task_per_period")]

    def __str__(self):
        return f"{self.service} {self.period}"


class Comment(models.Model):
    task = models.ForeignKey(Task, models.CASCADE, related_name="comments")
    by = models.ForeignKey(User, models.CASCADE)
    text = models.TextField()
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at"]


def doc_path(doc, filename):
    return f"client-{doc.client_id}/{timezone.now():%Y%m}/{doc.token}"


class Document(models.Model):
    STATUS = [(s, s) for s in ("Requested", "Uploaded", "Accepted", "From us")]
    client = models.ForeignKey(Client, models.CASCADE, related_name="documents")
    name = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=STATUS, default="Requested")
    note = models.CharField(max_length=300, blank=True)
    file = models.FileField(upload_to=doc_path, blank=True)
    filename = models.CharField(max_length=200, blank=True)
    token = models.CharField(max_length=40, blank=True)
    at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]


# ---------- Billing ----------
class BillDoc(models.Model):
    kind = models.CharField(max_length=3, choices=[("INV", "Tax invoice"), ("CN", "Credit note")])
    no = models.CharField(max_length=16, unique=True)
    date = models.DateField()
    client = models.ForeignKey(Client, models.PROTECT, null=True, blank=True, related_name="bills")
    order = models.ForeignKey(Order, models.SET_NULL, null=True, blank=True, related_name="invoices")
    against = models.ForeignKey("self", models.PROTECT, null=True, blank=True, related_name="credit_notes")
    reason = models.CharField(max_length=250, blank=True)
    name = models.CharField(max_length=200)
    gstin = models.CharField(max_length=15, blank=True)
    address = models.CharField(max_length=300)
    pos = models.CharField(max_length=2, choices=STATE_CHOICES)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=15, blank=True)
    taxable = models.DecimalField(max_digits=14, decimal_places=2)
    cgst = models.DecimalField(max_digits=14, decimal_places=2)
    sgst = models.DecimalField(max_digits=14, decimal_places=2)
    igst = models.DecimalField(max_digits=14, decimal_places=2)
    govt_fee = models.DecimalField(max_digits=14, decimal_places=2)
    govt_label = models.CharField(max_length=150, blank=True)
    round_off = models.DecimalField(max_digits=4, decimal_places=2)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    created_by = models.ForeignKey(User, models.PROTECT, null=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "no"]
        verbose_name = "invoice or credit note"
        verbose_name_plural = "invoices and credit notes"

    def __str__(self):
        return self.no


class BillLine(models.Model):
    bill = models.ForeignKey(BillDoc, models.CASCADE, related_name="lines")
    description = models.CharField(max_length=250)
    sac = models.CharField(max_length=8)
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["id"]


class Payment(models.Model):
    invoice = models.ForeignKey(BillDoc, models.PROTECT, related_name="payments")
    ref = models.CharField(max_length=40, unique=True)
    date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    tds = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    mode = models.CharField(max_length=60)
    notified = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, models.PROTECT, null=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "id"]


# ---------- Bank reconciliation and certificates ----------
class BankRecon(models.Model):
    client = models.ForeignKey(Client, models.CASCADE, related_name="recons")
    bank = models.CharField(max_length=80)
    last4 = models.CharField(max_length=4)
    month = models.DateField()  # first day of the month
    open_books = models.DecimalField(max_digits=14, decimal_places=2)
    open_bank = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["-month", "client__name"]
        unique_together = [("client", "bank", "last4", "month")]


class BookEntry(models.Model):
    recon = models.ForeignKey(BankRecon, models.CASCADE, related_name="books")
    date = models.DateField()
    party = models.CharField(max_length=200)
    ref = models.CharField(max_length=60, blank=True)
    direction = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["date", "id"]


class StatementLine(models.Model):
    recon = models.ForeignKey(BankRecon, models.CASCADE, related_name="statement")
    date = models.DateField()
    narration = models.CharField(max_length=300)
    direction = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    match = models.OneToOneField(BookEntry, models.SET_NULL, null=True, blank=True)
    how = models.CharField(max_length=80, blank=True)
    score = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["date", "id"]


class Certificate(models.Model):
    KINDS = [(k, k) for k in ("Net worth certificate", "Turnover certificate")]
    client = models.ForeignKey(Client, models.PROTECT, related_name="certificates")
    kind = models.CharField(max_length=40, choices=KINDS)
    purpose = models.CharField(max_length=200)
    as_of = models.DateField()
    rows = models.JSONField(default=list)
    liabilities = models.JSONField(default=list)
    prepared_by = models.ForeignKey(User, models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")
    status = models.CharField(max_length=10, default="In review")
    udin = models.CharField("UDIN", max_length=18, blank=True)
    issued = models.DateField(null=True)

    class Meta:
        ordering = ["-id"]


# ---------- Due dates ----------
class Holiday(models.Model):
    """PF and ESI due dates move to the next working day when they fall on one of these."""
    date = models.DateField(unique=True)
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return f"{self.date:%d %b %Y} {self.name}"


class NoticeSource(models.Model):
    name = models.CharField(max_length=120)
    url = models.URLField("Page to read", max_length=400)
    covers = models.CharField(max_length=200)
    active = models.BooleanField(default=True)
    last_ok = models.DateTimeField(null=True, blank=True, editable=False)
    last_error = models.CharField(max_length=200, blank=True, editable=False)

    def __str__(self):
        return self.name


class Notice(models.Model):
    """Every extension notice seen, so each is handled once."""
    source = models.ForeignKey(NoticeSource, models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    title = models.TextField()
    url = models.URLField(max_length=500, blank=True)
    result = models.CharField(max_length=250)
    seen = models.DateTimeField(auto_now_add=True)


class Extension(models.Model):
    filing = models.CharField(max_length=120, help_text="Exactly as shown on the calendar, for example: GSTR-3B for Nov")
    old_due = models.DateField("Original due date")
    new_due = models.DateField("Extended to")
    states = models.CharField(max_length=120, blank=True, help_text="State codes separated by commas. Empty means all of India")
    source = models.CharField(max_length=120)
    notice = models.TextField("Notification")
    url = models.URLField(max_length=500, blank=True)
    active = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created"]
        verbose_name = "due date extension"

    def clean(self):
        from .duedates import base_dues
        if self.old_due and self.new_due:
            if self.new_due <= self.old_due:
                raise ValidationError({"new_due": "An extension can only move a date later."})
            if not any(d["t"] == self.filing and d["d"] == self.old_due.day
                       for d in base_dues(self.old_due.year, self.old_due.month - 1)):
                raise ValidationError({"filing": "No filing with this name is due on the original date."})

    @property
    def state_list(self):
        return [s.strip() for s in self.states.split(",") if s.strip()]


# ---------- Records ----------
class Email(models.Model):
    """Every message the site sends. The worker sends the waiting ones and retries failures."""
    to = models.CharField(max_length=400)
    subject = models.CharField(max_length=250)
    body = models.TextField()
    attachment = models.BinaryField(null=True, blank=True)
    attachment_name = models.CharField(max_length=80, blank=True)
    secret = models.BooleanField(default=False)  # body is wiped after sending (codes and links)
    status = models.CharField(max_length=8, default="waiting")
    tries = models.PositiveSmallIntegerField(default=0)
    next_try = models.DateTimeField(default=timezone.now)
    error = models.CharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    sent = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]
        verbose_name = "email sent"
        verbose_name_plural = "emails sent"


class AuditLog(models.Model):
    at = models.DateTimeField(auto_now_add=True)
    who = models.CharField(max_length=200)
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=200, blank=True)
    detail = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True)

    class Meta:
        ordering = ["-at"]
        verbose_name = "change log entry"
        verbose_name_plural = "change log"
