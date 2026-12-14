"""Monthly 'permits issued' PDF reports that cities post (Orem, Riverton, West Jordan, Summit County, ...).
Finds the newest report links on the listed page, extracts the text, and keeps the lines for new buildings.
Claude (the Permit Watch routine) turns the lines into permits; no web searches needed."""
import re, io, datetime
from bs4 import BeautifulSoup
from pypdf import PdfReader
from .common import get, log, load, save, iid, today, score_text

def pull(src):
    seen = load("state/pdf_seen.json", {})
    urls = [src["url"]] if src["url"].lower().endswith(".pdf") or src.get("direct") else []
    if not urls:
        r = get(src["url"])
        if r:
            s = BeautifulSoup(r.text, "html.parser")
            for a in s.find_all("a", href=True):
                h, t = a["href"], a.get_text(" ", strip=True)
                if re.search(src.get("linkMatch", r"permit"), h + " " + t, re.I) and re.search(r"\.pdf|DocumentCenter/View", h, re.I):
                    urls.append(requests_join(src["url"], h))
    for u in guess_urls(src): urls.append(u)
    out = []
    for u in urls[: src.get("maxFiles", 3)]:
        r = get(u, timeout=90)
        if not r: continue
        sig = iid(u, len(r.content))
        if seen.get(u) == sig: continue
        seen[u] = sig
        try: text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages[:60])
        except Exception as e: log("pdf fail", u, e); continue
        lines = [l.strip() for l in text.splitlines() if re.search(src.get("lineMatch", r"new|single|family|dwelling|commercial|townhome|apartment|multi"), l, re.I)]
        out.append({"id": iid("pdf", u, sig), "source": "pdf:" + src["name"], "kind": "permit-report", "jurisdiction": src["jurisdiction"],
                    "url": u, "lines": lines[:800], "foundAt": today()})
    save("state/pdf_seen.json", seen); log("pdf", src["name"], len(out)); return out

def requests_join(base, href):
    from urllib.parse import urljoin; return urljoin(base, href)

MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"]
def guess_urls(src, back=2):
    """For sites that hide their index page: build the likely monthly file URLs for the last `back` months.
    WordPress files land in the upload month, which is usually the month after the report month."""
    out, t = [], datetime.date.today().replace(day=1)
    for i in range(1, back + 1):
        m = (t.month - i - 1) % 12 + 1; y = t.year - (1 if t.month - i < 1 else 0)
        up = datetime.date(y, m, 1) + datetime.timedelta(days=32)
        for pat in src.get("guess", []):
            out.append(pat.format(Y=y, Month=MONTHS[m - 1], upY=up.year, upM="%02d" % up.month))
    return out
