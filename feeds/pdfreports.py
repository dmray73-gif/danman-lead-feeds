"""Monthly 'permits issued' PDF reports that cities post (Orem, Riverton, West Jordan, Summit County, ...).
Finds the newest report links on the listed page, extracts the text, and keeps the lines for new buildings.
Claude (the Permit Watch routine) turns the lines into permits; no web searches needed."""
import re, io, datetime
from bs4 import BeautifulSoup
from pypdf import PdfReader
from .common import get, log, err, load, save, iid, today, score_text

ROW = re.compile(r"^(\d{1,2}/\d{1,2}/\d{4})\s+(\d{3,})\s+(.+?)\s+([A-Z]{2})\s+([A-Z0-9][A-Z0-9.\-]*)\s+(\d+\s+.+)$")

def pull_html(src):
    """Dec 20 2026 (Dan: Summit County "fix A"): a permit list posted as the page's own text (Summit County's Issued Building
    Permits page, updated in place). Keeps only lines not seen before, and for each new house or building its date, permit
    number, type, parcel and address, so the weekly run can look up the builder (the county list names no contractor)."""
    seen = load("state/html_seen.json", {}); mine = set(seen.get(src["name"], []))
    r = get(src["url"], timeout=90)
    if not r: return []
    if r.content[:5] == b"%PDF-":  # Summit County's page address serves the report itself, a PDF updated in place
        try: text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages)
        except Exception as e: err("pdf read failed", src["url"], e); return []
    else: text = BeautifulSoup(r.text, "html.parser").get_text("\n")
    lines = [" ".join(l.split()) for l in text.splitlines()]
    dbg = load("state/html_debug.json", {}); dbg[src["name"]] = {"checked": today(), "bytes": len(r.text), "lines": len(lines), "sample": [l for l in lines if l and ROW.match(l)][:8] or [l for l in lines if l][:12],
        "frames": [f.get("src", "") for f in BeautifulSoup(r.text, "html.parser").find_all(["iframe", "embed", "object"])][:5]}; save("state/html_debug.json", dbg)
    want = re.compile(src.get("lineMatch", r"new construction|new single|single family detached|multi|townho|duplex|commercial.*new|new commercial"), re.I)
    new, rows = [], []
    for l in lines:
        if not l or not want.search(l): continue
        h = iid(src["name"], l)
        if h in mine: continue
        mine.add(h); new.append(l)
        m = ROW.match(l)
        if m:
            d = m.group(1).split("/"); iso = f"{d[2]}-{int(d[0]):02d}-{int(d[1]):02d}"
            rows.append({"date": iso, "permit": m.group(2), "type": m.group(3), "area": m.group(4), "apn": m.group(5), "address": m.group(6).title()})
    if not seen.get(src["name"]) and len(new) > 40:   # first read: keep the year's lines as seen, report only the last 21 days
        cut = (datetime.date.today() - datetime.timedelta(days=21)).isoformat(); rows = [x for x in rows if x["date"] >= cut]
    seen[src["name"]] = sorted(mine)
    from . import common
    if not common.PROBE: save("state/html_seen.json", seen)
    if not new: log("html", src["name"], 0); return []
    out = [{"id": iid("html", src["name"], today(), len(new)), "source": "pdf:" + src["name"], "kind": "permit-report", "jurisdiction": src["jurisdiction"],
            "url": src["url"], "lines": new[:400], "newBuildings": rows[:200], "needsBuilder": True, "foundAt": today()}]
    log("html", src["name"], len(new), "new lines,", len(rows), "new buildings"); return out

def pull(src):
    if src.get("html"): return pull_html(src)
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
    from . import common
    if not common.PROBE: save("state/pdf_seen.json", seen)
    log("pdf", src["name"], len(out)); return out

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
