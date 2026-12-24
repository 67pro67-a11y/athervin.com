"""Due date extensions, applied with nobody approving them.

Rules that keep it safe:
- only pages on official .gov.in and .nic.in sites are read;
- a date moves only when the notice names one filing period and one new date, and only to a later date;
- anything unclear changes nothing and is emailed to the firm.
"""
import datetime as dt
import hashlib
import html
import io
import logging
import re
import urllib.request
from urllib.parse import urljoin, urlparse

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import outbox
from .duedates import MON, base_dues, refresh_tasks
from .ids import STATES
from .models import AuditLog, Extension, Firm, Notice, NoticeSource

log = logging.getLogger(__name__)
MONTHS = "january february march april may june july august september october november december".split()
M = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?:\s+day\s+of)?[\s.,-]+({M})\.?[\s,.-]+(\d{{4}})\b"
                  rf"|\b({M})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b"
                  r"|\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", re.I)
# notice wording -> start of the calendar title
FORMS = [
    (r"GSTR[\s-]*3B", r"GSTR-3B for "), (r"GSTR[\s-]*1\b", r"GSTR-1 for "), (r"\bIFF\b|invoice furnishing facility", r"IFF for "),
    (r"PMT[\s-]*0?6", r"PMT-06 "), (r"CMP[\s-]*0?8", r"CMP-08 "), (r"GSTR[\s-]*4\b", r"GSTR-4 "),
    (r"GSTR[\s-]*9", r"GSTR-9 "), (r"AOC[\s-]*4", r"AOC-4 "), (r"MGT[\s-]*7", r"MGT-7 "), (r"ADT[\s-]*1\b", r"ADT-1 "),
    (r"DIR[\s-]*3", r"DIR-3 KYC"), (r"form\s*(?:no\.?\s*)?11\b.*LLP|LLP.*form\s*(?:no\.?\s*)?11\b", r"LLP Form 11"),
    (r"form\s*(?:no\.?\s*)?8\b.*LLP|LLP.*form\s*(?:no\.?\s*)?8\b", r"LLP Form 8"), (r"annual general meeting|\bAGM\b", r"Company AGM"),
    (r"3CEB", r"Income tax: Form 3CEB"),
    (r"audit report|report of audit|3CA|3CB|44AB", r"Tax audit report"),
    (r"returns? of income|income[\s-]*tax returns?|\bITRs?\b", r"Income tax return |Income tax: ITR |Belated "),
    (r"TDS (?:statement|return)|statements? of (?:TDS|deduction)|\b2[4-7]E?Q\b", r"TDS return "),
    (r"advance tax", r"Income tax: advance tax "), (r"form\s*(?:no\.?\s*)?16\b", r"Income tax: Form 16"),
    (r"\bSFT\b|61A", r"Income tax: SFT"), (r"\bECR\b|\bEPF\b|provident fund|ESI contribution|\bESIC?\b", r"PF and ESI "),
]
EXTEND = re.compile(r"\bexten(?:d|ds|ded|ding|sion)\b", re.I)
DENIAL = re.compile(r"\b(?:no|not|fake|false|denie[sd]|rumou?rs?)\b[^.]{0,60}\bexten|exten[^.]{0,60}\b(?:is|are) (?:fake|false)\b", re.I)
PARTIAL = re.compile(r"\bdistricts?\b|flood|cyclone|certain (?:taxpayers|assessees|persons|class)|specified (?:area|taxpayers)|affected", re.I)


class Unclear(Exception):
    pass


def dates(text):
    """[(date, position)] for every date in the text."""
    out = []
    for m in DATE.finditer(text):
        g = m.groups()
        try:
            if g[0]:
                d, mo, y = int(g[0]), month_no(g[1]), int(g[2])
            elif g[3]:
                d, mo, y = int(g[4]), month_no(g[3]), int(g[5])
            else:
                d, mo, y = int(g[6]), int(g[7]), int(g[8])
            out.append((dt.date(y, mo, d), m.start()))
        except ValueError:
            continue
    return out


def month_no(word):
    return next(i for i, m in enumerate(MONTHS, 1) if m.startswith(word.lower()[:3]))


def parse(text, today=None):
    """{filing, old, new, states} from one notice. Raises Unclear with the reason when any part is in doubt."""
    today = today or timezone.localdate()
    text = " ".join(html.unescape(text).split())
    if DENIAL.search(text):
        raise Unclear("Says there is no extension")
    if PARTIAL.search(text):
        raise Unclear("Covers only some taxpayers or areas")
    forms = [title for word, title in FORMS if re.search(word, text, re.I)]
    # an audit report notice normally also mentions the return it belongs to
    if len(forms) != 1:
        raise Unclear("No filing recognised" if not forms else "Mentions more than one filing")

    found = dates(text)
    old = new = None
    # "... from 31 July 2026 to 15 September 2026", "due on 20 December 2026 ... extended to 27 December 2026"
    ext = EXTEND.search(text)
    for i, (d, pos) in enumerate(found):
        before = text[max(0, pos - 45):pos].lower()
        if re.search(r"\b(?:to|till|until|upto|up to|as)\s+(?:the\s+)?$", before) and pos > ext.start():
            if new and new != d:
                raise Unclear("Gives more than one new date")
            new = d
        elif re.search(r"\b(?:from|due (?:date )?(?:on|of|is|was)|falling due on|due by)\s+(?:the\s+)?$", before):
            if old and old != d:
                raise Unclear("Gives more than one original date")
            old = d
    if not new:
        raise Unclear("No new date found")
    if new < today:
        raise Unclear("The new date has already passed")

    # find the one calendar entry this is about
    periods = re.findall(rf"(?:month|period|quarter)s?[^.]{{0,40}}?\b({M})\b\.?,?\s*(\d{{4}})", text, re.I)
    period_months = {(int(y), month_no(m) - 1) for m, y in periods}
    if len(period_months) > 1:
        raise Unclear("Covers more than one period")
    hits, seen = [], old or new
    for back in range(0, 13):
        idx = seen.year * 12 + seen.month - 1 - back
        y, m = divmod(idx, 12)
        for x in base_dues(y, m):
            due = dt.date(y, m + 1, x["d"])
            if not re.match(forms[0], x["t"]) or due >= new:
                continue
            if old and due != old:
                continue
            if period_months:
                py, pm = next(iter(period_months))
                if (y, m) != ((py + 1, 0) if pm == 11 else (py, pm + 1)):
                    continue
            if not old and not period_months and (new - due).days > 120:
                continue
            hits.append((x["t"], due))
        if old:
            break
    if "quarter" in text.lower():
        hits = [h for h in hits if "quarter" in h[0] or h[0].startswith("CMP") or h[0].startswith("TDS return")] or hits
    if len(hits) != 1:
        raise Unclear("Could not match it to one due date" if not hits else "Matches more than one due date")
    if (new - hits[0][1]).days > 200:
        raise Unclear("The new date is unusually far away")

    states = [c for c, n in STATES.items() if c != "97" and re.search(rf"\b{re.escape(n)}\b", text, re.I)]
    if re.search(r"\b(?:state|union territory|registered in|except|other than)\b", text, re.I) and not states \
            or re.search(r"\b(?:except|other than|excluding)\b", text, re.I):
        raise Unclear("Applies to some states only, and they could not be read")
    return {"filing": hits[0][0], "old": hits[0][1], "new": new, "states": ",".join(states)}


def apply(found, source, notice, url=""):
    """Move the date on the calendar and on client tasks, then tell the clients affected."""
    ext, made = Extension.objects.get_or_create(
        filing=found["filing"], old_due=found["old"], new_due=found["new"], states=found["states"],
        defaults={"source": source, "notice": notice[:1000], "url": url[:500]})
    if made:
        announce(ext, refresh_tasks(ext.filing, ext.old_due))
        AuditLog.objects.create(who="Automatic", action="Due date extended", target=ext.filing,
                                detail=f"{ext.old_due} to {ext.new_due}. {notice[:300]}")
    return made


def announce(ext, moved):
    firm = Firm.get()
    for t in moved:
        if t.client.email:
            outbox.queue(t.client.email, f"New due date: {ext.filing} is now {ext.new_due:%d %b %Y}",
                         f"Dear {t.client.name},\n\nThe government has extended the due date for {t.service} ({t.period}).\n\n"
                         f"Earlier date: {ext.old_due:%d %b %Y}\nNew date: {ext.new_due:%d %b %Y}\n\n"
                         f"Your client portal shows the new date. You do not need to do anything.\n\nRegards,\n{firm.name}")


# ---------- reading the official pages ----------
def official(url):
    p = urlparse(url)
    host = p.hostname or ""
    return p.scheme == "https" and host.endswith((".gov.in", ".nic.in"))


class OfficialOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not official(newurl):
            raise ValueError("The page redirects to a site that is not official")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    if not official(url):
        raise ValueError("Not an official https .gov.in or .nic.in address")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; due-date-reader)"})
    with urllib.request.build_opener(OfficialOnly).open(req, timeout=30) as r:
        return r.read(8_000_000), r.headers.get_content_type()


def strip(markup):
    markup = re.sub(r"(?is)<(script|style).*?</\1>", " ", markup)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def items(raw, base):
    """[(title, link)] from an RSS feed or an ordinary web page."""
    text = raw.decode("utf-8", "replace")
    out = []
    if re.search(r"<rss|<feed|<item\b", text[:3000], re.I):
        for block in re.findall(r"(?is)<item\b.*?</item>", text):
            t = re.search(r"(?is)<title>(.*?)</title>", block)
            u = re.search(r"(?is)<link>(.*?)</link>", block)
            clean = [re.sub(r"(?s)<!\[CDATA\[(.*?)\]\]>", r"\1", x.group(1)).strip() if x else "" for x in (t, u)]
            out.append((strip(clean[0]), html.unescape(clean[1])))
        return out
    # each table row or list item is one notice; its first link is the document
    for block in re.findall(r"(?is)<tr\b.*?</tr>|<li\b.*?</li>|<a\b.*?</a>", text):
        u = re.search(r"""(?is)href\s*=\s*["']([^"'#]+)""", block)
        title = strip(block)
        if 15 < len(title) < 1500:
            out.append((title, urljoin(base, html.unescape(u.group(1))) if u else ""))
    return out


def document_text(url):
    raw, kind = fetch(url)
    if raw[:5] == b"%PDF-" or kind == "application/pdf":
        from pypdf import PdfReader
        return " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages[:3])
    return strip(raw.decode("utf-8", "replace"))


def read_item(title, url):
    """Try the title first, then the sentences of the linked document that speak of an extension."""
    try:
        return parse(title)
    except Unclear as e:
        why = e
    if DENIAL.search(title) or PARTIAL.search(title):
        raise why
    if official(url):
        body = " ".join(document_text(url).split())
        if PARTIAL.search(body):
            raise Unclear("Covers only some taxpayers or areas")
        for sentence in re.split(r"(?<=[a-z)0-9])\.\s+(?=[A-Z0-9(])", body):
            if EXTEND.search(sentence):
                try:
                    return parse(title + ". " + sentence)
                except Unclear as e:
                    why = e
    raise why


def check(source):
    """Read one source. Returns the number of dates moved."""
    changed = 0
    try:
        raw, _ = fetch(source.url)
        found = items(raw, source.url)
        if not found:
            raise ValueError("The page opened but no notices could be read from it")
    except Exception as e:
        source.last_error = f"{type(e).__name__}: {e}"[:200]
        source.save(update_fields=["last_error"])
        return 0
    for title, url in found:
        if not EXTEND.search(title):
            continue
        digest = hashlib.sha256(re.sub(r"\W+", "", title.lower()).encode()).hexdigest()
        if Notice.objects.filter(digest=digest).exists():
            continue
        try:
            hit = read_item(title, url)
            with transaction.atomic():
                made = apply(hit, source.name, title, url)
                Notice.objects.create(source=source, digest=digest, title=title, url=url[:500],
                                      result="Applied" if made else "Already applied")
            changed += made
        except Unclear as e:
            Notice.objects.create(source=source, digest=digest, title=title, url=url[:500], result=str(e)[:250])
            # old notices on the page are normal; only the ones that may matter are emailed
            if str(e) not in ("The new date has already passed", "Says there is no extension", "No filing recognised"):
                outbox.queue(Firm.get().hello_email, "Extension notice not applied: please read it",
                             f"A notice about an extension was found, but it was not clear enough to change a date.\n\n"
                             f"{title}\n{url}\n\nReason: {e}.\n\nNothing was changed. If it matters to your clients, add it in "
                             f"Settings > Due date extensions: {settings.SITE_URL}/manage/")
        except Exception as e:  # document could not be opened; tried again next hour
            log.warning("Notice not read (%s): %s", url, e)
    source.last_ok, source.last_error = timezone.now(), ""
    source.save(update_fields=["last_ok", "last_error"])
    return changed


def check_all():
    return sum(check(s) for s in NoticeSource.objects.filter(active=True))
