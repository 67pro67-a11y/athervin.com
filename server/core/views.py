"""Serves the website. index.html is the single design file; on the live site this adds the real data and live.js to it."""
import json
import secrets
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.http import FileResponse, Http404, HttpResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from . import state
from .models import Document

MARK = "/*LIVE*/"


@lru_cache(maxsize=1)
def source(stamp):
    html = (settings.REPO_DIR / "index.html").read_text(encoding="utf-8")
    live = (Path(__file__).parent / "live.js").read_text(encoding="utf-8")
    if html.count(MARK) != 1:
        raise RuntimeError("index.html must contain the /*LIVE*/ marker exactly once")
    if "</script" in live:
        raise RuntimeError("live.js must not contain a closing script tag")
    return html.replace(MARK, live)


def safe_json(data):
    """JSON that cannot close the script element it sits in."""
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


@never_cache
@require_safe
def page(request):
    files = [settings.REPO_DIR / "index.html", Path(__file__).parent / "live.js"]
    html = source(tuple(f.stat().st_mtime_ns for f in files))
    nonce = secrets.token_urlsafe(16)
    html = html.replace("<script>", f'<script nonce="{nonce}">')
    data = f'<script type="application/json" id="ath">{safe_json({**state.build(request.user), "csrf": get_token(request)})}</script>\n'
    at = html.rindex(f'<script nonce="{nonce}">')
    res = HttpResponse(html[:at] + data + html[at:])
    res["Content-Security-Policy"] = (
        f"default-src 'self'; script-src 'nonce-{nonce}'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    if request.get_host().startswith("staging."):
        res["X-Robots-Tag"] = "noindex, nofollow"
    return res


@never_cache
def document(request, pk):
    """Client files: only the client they belong to, or staff."""
    u = request.user
    d = Document.objects.filter(pk=pk).first() if u.is_authenticated else None
    if not d or not d.file or not (u.works_here or d.client_id == u.client_id):
        raise Http404
    return FileResponse(d.file.open("rb"), as_attachment=True, filename=d.filename, content_type="application/octet-stream")


def healthz(request):
    with connection.cursor() as c:
        c.execute("select 1")
    return HttpResponse("ok")


def robots(request):
    rule = "Disallow: /" if request.get_host().startswith("staging.") else "Disallow: /manage/\nDisallow: /api/"
    return HttpResponse(f"User-agent: *\n{rule}\n", content_type="text/plain")
