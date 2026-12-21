"""Monthly 'permits issued' PDF reports that cities post (Orem, Riverton, West Jordan, Summit County, ...).
Finds the newest report links on the listed page, extracts the text, and keeps the lines for new buildings.
Claude (the Permit Watch routine) turns the lines into permits; no web searches needed."""
import re, io, datetime
from bs4 import BeautifulSoup
from pypdf import PdfReader
from .common import get, log, err, load, save, iid, today, score_text

ROW = re.compile(r"^(\d{1,2}/\d{1,2}/\d{4})\s+(\d{3,})\s+(.+?)\s*\b([A-Z]{2})\s+([A-Z0-9][A-Z0-9.\-]*)\s+(\d+\s+.+)$")
# Orem's monthly list: date, permit no., type, contractor, address, valuation
OREM = re.compile(r"^(\d{1,2}/\d{1,2}/\d{4})\s+(\d{2}-\d+)\s+(Accessory Apartment|Single Family Dwelling|New Commercial Build|Multi[- ]Family[A-Za-z ]*?Dwelling|Town ?homes?|Duplex|Commercial [A-Z][a-z]+)\s+(.+?)\s+(\d+\s+[NSEW]\b.*?)\s+\$([\d,.]+)$")

def _iso(d):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(d)); return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else str(d)[:10]

def parse_summit(l):
    m = ROW.match(l)
    return {"date": _iso(m.group(1)), "permit": m.group(2), "type": m.group(3), "area": m.group(4), "apn": m.group(5), "address": m.group(6).title()} if m else None

def parse_orem(l):
    m = OREM.match(l)
    return {"date": _iso(m.group(1)), "permit": m.group(2), "type": m.group(3), "contractor": m.group(4), "address": m.group(5), "valuation": m.group(6).replace(",", "")} if m else None

def parse_xlsx(content):
    """A monthly permit list posted as a spreadsheet (Riverton). The header row is found by its 'contractor' and 'issue date'
    columns; a row with text in only one cell is the group heading (Building-SFR Permit, ...) for the rows below it."""
    from openpyxl import load_workbook
    out = []
    for ws in load_workbook(io.BytesIO(content), data_only=True).worksheets:
        col, group = None, ""
        for raw in ws.iter_rows(values_only=True):
            r = [("" if c is None else c) for c in raw]; low = [str(c).strip().lower() for c in r]; full = [str(c).strip() for c in r if str(c).strip()]
            if any("contractor" in c for c in low) and any("issue" in c for c in low):
                f = lambda rx: next((i for i, c in enumerate(low) if re.search(rx, c)), None)
                col = {"date": f("issue"), "description": f("desc"), "contractor": f("contractor"), "address": f("address"), "subdivision": f("subdiv"), "valuation": f("valu"), "permit": f("permit ?(#|no|num)"), "group": f("permit ?type|^type")}; continue
            if len(full) == 1: group = re.sub(r"^group:\s*", "", full[0], flags=re.I); continue
            if not col or col["date"] is None: continue
            g = lambda k: str(r[col[k]]).strip() if col.get(k) is not None and col[k] < len(r) else ""
            d = r[col["date"]]; d = d.date().isoformat() if isinstance(d, datetime.datetime) else _iso(d)
            if not re.match(r"\d{4}-\d\d-\d\d$", d): continue
            out.append({"date": d, "permit": g("permit"), "type": g("group") or group, "description": g("description"), "contractor": g("contractor"), "address": g("address"), "subdivision": g("subdivision"), "valuation": re.sub(r"[^\d.]", "", g("valuation"))})
    return out

ROLES = r"(?:General Contractor|Mechanical Contractor|Electrical Contractor|Plumbing Contractor|[A-Z][A-Za-z]+ Contractor|Contractor|Authorized Agent|Applicant|Architect|Engineer|Owner|Designer|Tenant)"
BIZNAME = re.compile(r"\b(LLC|L\.L\.C|INC|CORP|CORPORATION|COMPANY|CO|LTD|LP|HOMES?|BUILDERS?|CONSTRUCTION|CONTRACT\w*|DEVELOPMENT|BUILDINGS?|GROUP)\b", re.I)

def parse_ogden(text):
    """Ogden's monthly report is every permit printed in full. Each contact is name / address / phone / email / role, and the next
    name can follow the role on the same line. Keeps new buildings, additions and commercial remodels, with the general contractor
    (or a company applicant) and its business phone. Owners, private people and every email are never kept: this repo is public."""
    out = []
    for rec in re.split(r"(?=Permit No\.\s*BLD)", text):
        g = lambda rx: (re.search(rx, rec) or [None, ""])[1].strip()
        num, typ, cls = g(r"Permit No\.\s*(\S+)"), g(r"Permit Type:\s*(.*)"), g(r"Work Classification:\s*(.*)")
        if not num or not (cls in ("New Build", "Addition", "Tenant Improvement") or (cls == "Remodel" and "Commercial" in typ)): continue
        body = rec.split("Parcel Number", 1)[-1].split("\nContacts", 1)[0]
        who, pos = [], 0
        for m in re.finditer(r"(?m)^" + ROLES + r"(?=\s|$)", body):
            seg = [l.strip() for l in body[pos:m.start()].splitlines() if l.strip()]; pos = m.end()
            if seg: ph = re.search(r"\(?\d{3}\)?[ -]\d{3}-\d{4}", " ".join(seg)); who.append((m.group(0), seg[0], ph.group(0) if ph else ""))
        pick = next((w for r in ("General Contractor", "Contractor", "Applicant") for w in who if w[0] == r and (r != "Applicant" or BIZNAME.search(w[1])) and not re.search(r"architect|engineer|design", w[1], re.I)), None)
        if not pick: continue
        a = re.search(r"(?m)^(.*?)\s*,\s*OGDEN, UT", rec, re.I)
        desc = " ".join(g(r"Description:\s*([\s\S]*?)\nValuation:").split())[:160]
        out.append({"date": _iso(g(r"Issue Date:\s*(\S+)")), "permit": num, "type": typ + " " + cls, "description": desc, "contractor": pick[1],
                    "phone": pick[2] if BIZNAME.search(pick[1]) else "", "address": a.group(1) if a else "", "valuation": g(r"Valuation:\s*\$([\d.,]+)").replace(",", "")})
    return out

def newest_first(urls):
    """Monthly files named by month: newest month first (Riverton lists January first, so only January and February were read)."""
    M = [m.lower() for m in MONTHS]
    def k(u):
        m = re.search(r"(" + "|".join(M) + r")[-_ ]*(20\d\d)", u, re.I)
        return (int(m.group(2)), M.index(m.group(1).lower())) if m else (0, 0)
    return sorted(dict.fromkeys(urls), key=k, reverse=True)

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
        x = parse_summit(l)
        if x: rows.append(x)
    if not seen.get(src["name"]) and len(new) > 40:   # first read: keep the year's lines as seen, report only the last 120 days (the county posts weeks late)
        cut = (datetime.date.today() - datetime.timedelta(days=120)).isoformat(); rows = [x for x in rows if x["date"] >= cut]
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
        r = get(src["url"], delay=src.get("delay", 1.0))
        if r:
            s = BeautifulSoup(r.text, "html.parser")
            for a in s.find_all("a", href=True):
                h, t = a["href"], a.get_text(" ", strip=True)
                if re.search(src.get("linkMatch", r"permit"), h + " " + t, re.I) and re.search(r"\.pdf|\.xlsx|DocumentCenter/View", h, re.I):
                    urls.append(requests_join(src["url"], h))
    for u in guess_urls(src): urls.append(u)
    out = []
    for u in newest_first(urls)[: src.get("maxFiles", 3)]:
        r = get(u, timeout=150, delay=src.get("delay", 1.0))
        if not r: continue
        sig = iid(u, len(r.content))
        if seen.get(u) == sig: continue
        if ".xlsx" not in u.lower(): seen[u] = sig
        if ".xlsx" in u.lower():
            try: permits = parse_xlsx(r.content)
            except Exception as e: err("xlsx read failed", u, e); continue
            if not permits: err("no permit rows found in", u); continue
            seen[u] = sig
            out.append({"id": iid("pdf", u, sig), "source": "pdf:" + src["name"], "kind": "permit-report", "jurisdiction": src["jurisdiction"],
                        "url": u, "permits": permits[:400], "lines": [], "foundAt": today()}); continue
        try: text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages[:src.get("maxPages", 60)])
        except Exception as e: log("pdf fail", u, e); seen.pop(u, None); continue
        if src.get("format") == "ogden":
            permits = parse_ogden(text)
            if not permits: err("no permit records read from", u); seen.pop(u, None); continue
            out.append({"id": iid("pdf", u, sig), "source": "pdf:" + src["name"], "kind": "permit-report", "jurisdiction": src["jurisdiction"],
                        "url": u, "permits": permits[:400], "lines": [], "foundAt": today()}); continue
        lines = [l.strip() for l in text.splitlines() if re.search(src.get("lineMatch", r"new|single|family|dwelling|commercial|townhome|apartment|multi"), l, re.I)]
        out.append({"id": iid("pdf", u, sig), "source": "pdf:" + src["name"], "kind": "permit-report", "jurisdiction": src["jurisdiction"],
                    "url": u, "lines": lines[:800], "permits": [x for x in map(parse_orem, lines) if x], "foundAt": today()})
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
