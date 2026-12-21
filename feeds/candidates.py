"""Turn the big rolling feed (data/latest.json, ~1,300 noisy items) into a short list of real companies worth a sales look.

Output: data/candidates.json, usually 10-60 rows. Each row is one company with the projects that named it.
The weekly DanMan Leads run reads only this file, so Claude never has to wade through the raw agendas.
Public records only. Dan's own lead list is never stored here (this repo is public); the weekly run
skips companies already in Leads, or already assigned to a Hansen rep, on its side.
"""
import re, datetime
from .common import load, save, log

# A name must look like a business to count.
BIZ = re.compile(r"\b(LLC|L\.L\.C\.?|L\.C\.|Inc\.?|Incorporated|Corp\.?|Corporation|Homes|Home Builders?|Builders?|Construction|Contractors?|"
                 r"Development|Developers?|Communities|Partners|Properties|Companies|Ventures|Holdings|Investments?|Capital|"
                 r"Realty|Real Estate|Living|Architects?|Architecture|Design Build|Design-Build)\b", re.I)
# Words that mean the name is really a phrase, a place, a zone or a government body.
JUNK = re.compile(r"\b(ordinance|resolution|agenda|minutes|hearing|notice|item|zone|zoning|rezone|amendment|land use|future land|general plan|"
                  r"single[- ]family|multi[- ]family|medium density|low density|high density|planned (unit )?development|master (planned )?development|"
                  r"rural residential|residential development|site development|new development|new construction|road|roadway|street|"
                  r"maintenance|bike path|international (building|residential)|equivalent residential|accessory|calendar|entity|public body|"
                  r"city|town|county|state of|municipal|department|dept|district|authority|commission|council|committee|board|"
                  r"school|church of|university|college|hospital|utah transit|udot|power|gas|water|sewer|irrigation|fire|police|"
                  r"engineer|engineering|surveying|surveyors?|geotech|consulting engineers?|traffic|title (insurance|company)|bank|credit union|"
                  r"forensic|nursing|shred|auto group|equipment|vehicle|youth sports|emergency group|gas station|maverik)\b", re.I)
KEEP_ROLES = {"applicant", "developer", "builder", "owner", "company", "petitioner", "representative", "contractor", "sponsor", "agent", "property owner"}
GOOD_ROLES = {"developer", "builder", "contractor", "applicant", "petitioner"}
SIZE = re.compile(r"(\d[\d,]*)\s*(units?|lots?|homes|townhomes?|townhouses?|dwelling units?|apartments?|beds?)", re.I)

LOOKUP_DAYS = 90
PER_WEEK = 4   # the weekly run spends one search on each

def norm(s):
    s = re.sub(r"\(.*?\)", " ", s.lower())
    s = re.sub(r"\b(llc|l\.l\.c|l\.c|inc|incorporated|corp|corporation|co|company|the|lc)\b\.?", " ", s)
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())

SUFFIX = {"llc","l.l.c","l.l.c.","l.c.","lc","inc","inc.","incorporated","corp","corp.","corporation","homes","home","builders","builder","construction",
          "contractors","contractor","development","developers","developer","communities","partners","properties","companies","company","co","co.",
          "ventures","holdings","investments","investment","capital","residential","realty","real","estate","living","architects","architect",
          "architecture","design","build","design-build","group","and","&","of","the"}
# Words that, on their own in front of "Development" etc., make a phrase rather than a company name.
GENERIC = set("""final preliminary future existing anticipated projected phased phase land unit units townhome townhomes traditional neighborhood mixed use
model tiny post other projects actual cost performance vicinity map applicable regulations scope work description category date added proposed
convenient commercial promote narrative east west north south plan library hall planned community trails long valley building height
skye estates assisted senior affordable housing new low impact lid mitigation residential single family multi apartment apartments condo
condominium subdivision site lot lots acre acres total private public general master overall initial interim temporary permanent primary
secondary adjacent surrounding nearby local regional economic community downtown center centre district city town county area
proposed restated requested amended agreement or d this chair member interests transit oriented military installation defense livable
urban growth pud scope description category added attn aicpcommunity aicp elk ridge sun river commons orchard view ironton yards
spanish fork lindon heber minimum patio corner twin manufactured contact draft before starting status during
business park cluster cottages services work""".split())
TRAIL = re.compile(r"(\s+(\d+[\w.\-]*|[a-z]\.?|of|\d+ of \d+.*|[0-9.\-]+))+$")
LEAD = re.compile(r"^.*?\b(?:of|with|by|for|from|representing)\s+(?=[A-Z])")

def clean(name):
    n = " ".join(str(name or "").replace("\u00a0", " ").split()).strip(" ,.;:-")
    n = re.sub(r"\s+\d+(\s+of\s+\d+)?(\s+\d+)*$", "", n)          # "Oakwood Homes 3 of 24 4" -> "Oakwood Homes"
    n = re.sub(r"\s+(\d+(\.\w)?|[0-9]+\.\s*\d+-\d+|[a-z]\.?)$", "", n).strip(" ,.;:-")
    if LEAD.match(n): n = LEAD.sub("", n)                       # "Brandon Harris of Altus Development" -> "Altus Development"
    n = re.sub(r"\s+\d[\w.\- ]*$", "", n).strip(" ,.;:-")
    n = re.sub(r"\s+(Attn|Attention|c/o)\b.*$", "", n, flags=re.I)
    n = re.sub(r"^.*\b(Chair|Member|Director|Manager|Mayor|Planner)\b\s+", "", n)
    w = n.split()
    while len(w) > 1 and re.fullmatch(r"[A-Z]{1,2}\.?|[A-Z]\.|Of|OF|If|IF", w[0]) and not re.fullmatch(r"[A-Z]{2}", w[0] if len(w)>2 and w[1][0].isupper() and w[0] not in ("OF","IF") else ""):
        w = w[1:]
    while len(w) > 2 and (w[0].isupper() and len(w[0]) > 2 and not re.search(r"\b(LLC|INC)\b", " ".join(w[1:])) and w[0].lower() not in SUFFIX
                          or w[0].lower().strip(".,") in GENERIC):
        w = w[1:]
    n = " ".join(w)
    if not (3 <= len(n) <= 60) or len(n.split()) > 6: return ""
    if n.isupper() and len(n.split()) > 3: return ""
    if not BIZ.search(n) or JUNK.search(n): return ""
    core = [w for w in re.findall(r"[A-Za-z][A-Za-z'&.\-]*", n) if w.lower().strip(".") not in SUFFIX]
    if not core: return ""                                       # "Developer", "Contractor", "Model Homes" alone
    if all(w.lower() in GENERIC for w in core): return ""         # "Final Development", "Tiny Homes"
    if not any(w[0].isupper() and w.lower() not in GENERIC for w in core): return ""
    return n

def units(sizes):
    best = 0
    for s in sizes or []:
        m = SIZE.search(str(s))
        if m:
            try: best = max(best, int(m.group(1).replace(",", "")))
            except ValueError: pass
    return best

def score(row):
    s = 40
    if row["roles"] & GOOD_ROLES: s += 15
    if re.search(r"\b(homes|builders?|construction|contractors?|communities|development|developers?)\b", row["company"], re.I): s += 15
    u = row["units"]
    s += 20 if u >= 50 else 12 if u >= 10 else 5 if u > 0 else 0
    if row["kinds"] & {"permit", "permit-report"}: s += 10  # a permit means insulation is close
    return min(s, 100)

NEWB = re.compile(r"new construction|new single|new multi|multi-?family|townho|duplex|new commercial|commercial.*new construction", re.I)
MINOR = re.compile(r"re-?roof|roofing|solar|mechanical|furnace|electrical|plumbing|water heater|garage|deck|fence|pool|sign\b|demo|accessory|battery|batteries", re.I)
NOTBLDG = re.compile(r"water tank|light pole|footings only|retaining wall|monument|cell tower|antenna", re.I)
BUILDJOB = re.compile(r"\bSFR\b|\bMFR\b|single family|multi-?family|dwelling|town ?home|duplex|apartment|new home|new house|addition|rebuild|commercial|tenant|\bTI\b|shell|warehouse|office", re.I)
NOTCO = re.compile(r"owner|homeowner|\bself\b|^n/?a$|^none$|^tbd$|^$", re.I)

def permit_names(it):
    """Dec 21 2026: builders named on the monthly permit lists (Orem, Riverton) never reached the candidates, because only the
    agenda parties were read. New homes, commercial builds and tenant finishes only; owner-builders are left out."""
    from .pdfreports import parse_orem
    P = it.get("permits") or [x for x in map(parse_orem, it.get("lines") or []) if x]
    for p in P:
        c = " ".join(str(p.get("contractor", "")).split()); what = (p.get("type", "") + " " + p.get("description", "")).strip()
        big = "New Build" in what and float(p.get("valuation") or 0) >= 200000   # a whole new building; its text may mention a garage or deck
        if NOTCO.search(c) or NOTBLDG.search(what) or (MINOR.search(what) and not big) or not BUILDJOB.search(what): continue   # siding, foundation repair, carports ... are not builders
        yield c, p, what

def builder_lookups(feed, since):
    """Dec 20 2026 (Dan: Summit County "fix A"): new houses and buildings from permit lists that name no builder (Summit County),
    newest first, for the weekly run to look up the builder (a few searches a week)."""
    from .pdfreports import parse_summit
    since = (datetime.date.today() - datetime.timedelta(days=LOOKUP_DAYS)).isoformat()   # Dec 21 2026: the county posts its list about a
    out = []                                       # month late, so a 21-day window was always empty; insulation follows a permit by months
    for it in feed.get("items", []):
        if not it.get("needsBuilder"): continue
        for r in [x for x in map(parse_summit, it.get("lines") or []) if x] or it.get("newBuildings") or []:
            if r.get("date", "") >= since and NEWB.search(r.get("type", "")): out.append(dict(r, jurisdiction=it.get("jurisdiction", ""), source=it.get("source", ""), url=it.get("url", "")))
    seen, uniq = {}, []
    for r in sorted(out, key=lambda x: (x.get("date", ""), x.get("permit", "")), reverse=True):
        lot = r["date"] + re.sub(r"-[^-]*\d[^-]*(-AM)?$", "", r.get("apn", ""))  # lots of one subdivision permitted the same day: one builder, one search
        if any(r.get("permit") == u.get("permit") for u in uniq): continue
        if lot in seen and "-" in r.get("apn", ""): seen[lot].setdefault("alsoAt", []).append(r["address"]); continue
        seen[lot] = r; uniq.append(r)
    # Four a week, never the same permit twice: this week's picks stay put all week (the weekly run reads them Sunday night)
    y, w, _ = datetime.date.today().isocalendar(); wk = f"{y}-W{w:02d}"
    served = load("state/lookups_served.json", {})
    pick = [r for r in uniq if served.get(r.get("permit")) == wk]
    for r in uniq:
        if len(pick) >= PER_WEEK: break
        if r.get("permit") and r["permit"] not in served: served[r["permit"]] = wk; pick.append(r)
    save("state/lookups_served.json", served)
    return pick

def build(days=21, limit=60):
    feed = load("data/latest.json", {"items": []})
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    rows = {}
    for it in feed.get("items", []):
        when = it.get("meetingDate") or it.get("issuedDate") or it.get("foundAt", "")[:10]
        if when and when < since and it.get("foundAt", "")[:10] < since: continue
        names = []
        if it.get("kind") in ("permit", "permit-report"):
            for k in ("contractor", "applicant", "builder"):
                if it.get(k): names.append((k if k != "applicant" else "applicant", it[k]))
        for p in it.get("parties") or []:
            if str(p.get("role", "")).lower() in KEEP_ROLES: names.append((str(p.get("role", "")).lower(), p.get("name", "")))
        for role, raw in names:
            name = clean(raw)
            if not name: continue
            key = norm(name)
            if len(key) < 4: continue
            r = rows.setdefault(key, {"company": name, "roles": set(), "kinds": set(), "units": 0, "projects": []})
            r["roles"].add(role); r["kinds"].add(it.get("kind", ""))
            u = units(it.get("sizes")) or units([it.get("description", ""), it.get("title", "")])
            r["units"] = max(r["units"], u)
            if len(r["projects"]) < 4 and not any(p["url"] == it.get("url") for p in r["projects"]):
                r["projects"].append({"what": (it.get("title") or it.get("description") or "")[:120], "where": it.get("entity") or it.get("jurisdiction") or it.get("city") or "",
                                      "date": when, "size": ", ".join((it.get("sizes") or [])[:3]) or (str(it.get("valuation")) if it.get("valuation") else ""),
                                      "kind": it.get("kind", ""), "url": it.get("url", "")})
        # builders named on permit lists: a business name, or any contractor on a job of $100,000 or more
        for raw, p, what in permit_names(it):
            try: val = float(p.get("valuation") or 0)
            except ValueError: val = 0
            name = raw.strip(" ,.;") if (BIZ.search(raw) or val >= 100000) and 3 <= len(raw) <= 60 and not JUNK.search(raw) else ""
            if name.isupper(): name = " ".join(w if w.strip(".,") in ("LLC", "LC", "II", "III") or len(w.strip(".")) == 1 else w.title() for w in name.split())
            key = norm(name) if name else ""
            if len(key) < 4: continue
            r = rows.setdefault(key, {"company": name, "roles": set(), "kinds": set(), "units": 0, "projects": []})
            r["roles"].add("contractor"); r["kinds"].add("permit")
            if p.get("phone"): r["phone"] = p["phone"]
            if len(r["projects"]) < 4:
                r["projects"].append({"what": what[:120], "where": ", ".join(x for x in (p.get("address"), it.get("jurisdiction")) if x), "date": p.get("date", ""),
                                      "size": "$" + format(int(val), ",") if val else "", "kind": "permit", "permit": p.get("permit", ""), "url": it.get("url", "")})
    out = []
    for key, r in rows.items():
        r["score"] = score(r)
        out.append({"key": key, "company": r["company"], "roles": sorted(r["roles"]), "units": r["units"], "score": r["score"], **({"phone": r["phone"]} if r.get("phone") else {}), "projects": r["projects"]})
    out.sort(key=lambda x: (-x["score"], -x["units"], x["company"].lower()))
    out = out[:limit]
    save("data/candidates.json", {"updated": datetime.datetime.utcnow().isoformat() + "Z", "windowDays": days, "count": len(out),
                                  "about": "Real company names from the last %d days of Utah planning agendas and permits. Public records only." % days,
                                  "staleSources": load("data/health.json", {}).get("stale", []), "candidates": out,
                                  "builderLookups": builder_lookups(feed, since)})
    log("candidates:", len(out))
    return out

if __name__ == "__main__": build()
