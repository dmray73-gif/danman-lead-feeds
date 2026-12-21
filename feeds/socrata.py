"""Permit datasets on Socrata open-data portals (opendata.utah.gov, data.slc.gov ...). Dec 20 2026, Salt Lake City (its
Accela search page stopped returning rows). sources.json gives the portal domain and either the dataset id or words to find it
in the portal's catalog. The date field and the field map are read from the dataset's own columns; the real column names are
saved in state/socrata_fields.json. A dataset that is only a map or a link (no table) is reported as an error, not as 0 permits."""
import datetime, re
from .common import get, log, err, iid, today, load, save
from .arcgis import GUESS, DATEPREF

def find(src):
    if src.get("dataset"): return src["dataset"], src.get("datasetName", "")
    r = None
    for url, prm in ((f"https://{src['domain']}/api/catalog/v1", {"q": src.get("q", "building permits"), "limit": 20}),
                     ("https://api.us.socrata.com/api/catalog/v1", {"domains": src["domain"], "q": src.get("q", "building permits"), "limit": 20}),
                     (f"https://{src['domain']}/api/views.json", {"q": src.get("q", "building permits"), "limit": 20})):
        r = get(url, params=prm)
        if r: break
    if not r: return None, ""
    m = re.compile(src.get("nameMatch", r"permit"), re.I)
    js = r.json(); res_list = js.get("results", []) if isinstance(js, dict) else [{"resource": {"id": v.get("id"), "name": v.get("name", ""), "type": "dataset" if v.get("viewType") == "tabular" else v.get("viewType", "")}} for v in js]
    save("state/socrata_catalog.json", [x.get("resource", {}).get("name", "") + " | " + str(x.get("resource", {}).get("id")) + " | " + str(x.get("resource", {}).get("type")) for x in res_list][:30])
    for res in res_list:
        rs = res.get("resource", {})
        if m.search(rs.get("name", "")) and rs.get("type") in ("dataset", "filter"): return rs["id"], rs.get("name", "")
    names = "; ".join(res.get("resource", {}).get("name", "") + " (" + str(res.get("resource", {}).get("type", "")) + ")" for res in res_list[:6])
    err("no permit table found on", src["domain"], "for", src.get("q"), "- the catalog has:", names[:200]); return None, ""

def pull(src, days=21):
    did, dname = find(src)
    if not did: return []
    base = f"https://{src['domain']}"
    r = get(f"{base}/api/views/{did}.json")
    if not r: return []
    meta = r.json(); cols = [c for c in meta.get("columns", []) if not c.get("fieldName", "").startswith(":")]
    if not cols: err("dataset has no table (map or link only):", dname or did); return []
    names = [c["fieldName"] for c in cols]
    dates = [c["fieldName"] for c in cols if c.get("dataTypeName") in ("calendar_date", "date", "floating_timestamp")]
    df = src.get("dateField") if src.get("dateField") in names else next((d for d in dates if DATEPREF.search(d)), dates[0] if dates else None)
    mp = {k: v for k, v in (src.get("map") or {}).items() if v in names}
    for k, rx in GUESS:
        if k not in mp:
            hit = next((n for n in names if re.search(rx, n, re.I) and n not in mp.values()), None)
            if hit: mp[k] = hit
    seen = load("state/socrata_fields.json", {}); seen[did] = {"name": dname or meta.get("name"), "dateField": df, "map": mp, "fields": names, "checked": today()}; save("state/socrata_fields.json", seen)
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    params = {"$limit": 5000}
    if df: params.update({"$where": f"{df} >= '{since}T00:00:00'", "$order": f"{df} DESC"})
    else: err("no date column on", dname or did, "- reading the newest 5000 rows")
    r = get(f"{base}/resource/{did}.json", params=params, timeout=90)
    if not r: return []
    out = []
    for a in r.json():
        g = lambda k: a.get(mp[k], "") if mp.get(k) else ""
        out.append({"id": iid("socrata", src["name"], g("number") or a.get(":id") or str(sorted(a.items()))[:80]), "source": "socrata:" + src["name"], "kind": "permit",
                    "jurisdiction": g("city") or src["jurisdiction"], "permitNumber": g("number"), "type": g("type"), "description": g("description"),
                    "address": g("address"), "valuation": g("valuation"), "contractor": g("contractor"), "applicant": g("applicant"), "status": g("status"),
                    "issuedDate": str(a.get(df, ""))[:10] if df else "", "url": f"{base}/d/{did}", "raw": {k: v for k, v in a.items() if v not in (None, "")}, "foundAt": today()})
    log("socrata", src["name"], dname, len(out)); return out
