"""City/county permit layers published on ArcGIS REST. Each source in sources.json gives the service or layer URL.
Dec 20 2026: the layer, its date field and the field map are found from the service itself when sources.json leaves them out
(a MapServer URL with no layer number: every layer whose name says permit is read), and the real field names are saved in
state/arcgis_fields.json so they can be checked. Queries only what changed recently."""
import datetime, re
from .common import get, log, err, iid, today, load, save

GUESS = [("number", r"PERMIT.?(NUM|NO|NUMBER|ID)$|^PERMIT$|RECORD.?(NUM|NO|ID)|^PERMITNO"), ("type", r"TYPE|CLASS|CATEGORY"),
         ("description", r"DESC|SCOPE|PROJECT.?NAME|WORK.?DESC"), ("address", r"ADDR|SITUS|LOCATION"), ("valuation", r"VALU|COST|JOB.?VAL"),
         ("contractor", r"CONTRACT|BUILDER|LICENSED"), ("applicant", r"APPLICANT|COMPANY"), ("city", r"CITY|JURIS|MUNIC"), ("status", r"STATUS")]
DATEPREF = re.compile(r"ISSU|APPROV|FINAL|PERMIT.?DATE|APPLIED|DATE", re.I)

def _json(url, **p):
    r = get(url, params=dict(p, f="json"), delay=1.0)
    if not r: return None
    try: js = r.json()
    except Exception: err("not JSON:", url); return None
    if isinstance(js, dict) and js.get("error"): err("ArcGIS error", js["error"].get("code"), js["error"].get("message"), url); return None
    return js

def layers(src):
    """The layer URLs to read: the URL itself when it ends in a layer number, else every permit layer of the service."""
    u = src["url"].rstrip("/")
    if re.search(r"/(MapServer|FeatureServer)/\d+$", u): return [u]
    js = _json(u)
    if not js: return []
    L = [l for l in (js.get("layers") or []) if not l.get("subLayerIds")]
    if not L: err("no layers in service", u, "keys:", ",".join(k for k in js.keys() if k in ("layers","tables","error","serviceDescription","mapName")), "layers:", str(js.get("layers"))[:150], "tables:", ",".join(t.get("name", "") for t in (js.get("tables") or [])[:6])); return [f"{u}/{t['id']}" for t in (js.get("tables") or []) if re.search(src.get("layerMatch", r"permit"), t.get("name", ""), re.I)]
    m = re.compile(src.get("layerMatch", r"permit"), re.I)
    pick = [l for l in L if m.search(l.get("name", ""))] or L[:1]
    save("state/arcgis_layers.json", dict(load("state/arcgis_layers.json", {}), **{u: [l.get("name", "") + " #" + str(l.get("id")) for l in L][:40]}))
    return [f"{u}/{l['id']}" for l in pick]

def describe(lu, src):
    js = _json(lu)
    if not js: return None
    F = [f for f in (js.get("fields") or [])]
    names = [f["name"] for f in F]
    dates = [f["name"] for f in F if f.get("type") == "esriFieldTypeDate"]
    df = src.get("dateField") if src.get("dateField") in names else next((d for d in dates if DATEPREF.search(d)), dates[0] if dates else None)
    mp = dict(src.get("map") or {})
    mp = {k: v for k, v in mp.items() if v in names}
    for k, rx in GUESS:
        if k not in mp:
            hit = next((n for n in names if re.search(rx, n, re.I) and n not in mp.values()), None)
            if hit: mp[k] = hit
    seen = load("state/arcgis_fields.json", {}); seen[lu] = {"layer": js.get("name"), "dateField": df, "map": mp, "fields": names, "checked": today()}
    save("state/arcgis_fields.json", seen)
    if not df: err("no date field on layer", lu, "fields:", ",".join(names)[:150])
    return {"dateField": df, "map": mp, "name": js.get("name", "")}

def pull(src, days=45):
    since = (datetime.datetime.utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%d")
    out = []
    for lu in layers(src):
        d = describe(lu, src)
        if not d or not d["dateField"]: continue
        n0 = len(out)
        where = src.get("where") or f"{d['dateField']} >= DATE '{since}'"
        off = 0
        while True:
            js = _json(lu + "/query", where=where, outFields="*", resultOffset=off, resultRecordCount=500,
                       orderByFields=d["dateField"] + " DESC", returnGeometry="false")
            if not js: break
            feats = js.get("features", [])
            for f in feats:
                a = f.get("attributes", {}); m = d["map"]
                g = lambda k: a.get(m[k], "") if m.get(k) else ""
                dt = a.get(d["dateField"])
                if isinstance(dt, (int, float)): dt = datetime.datetime.utcfromtimestamp(dt / 1000).date().isoformat()
                out.append({"id": iid("arcgis", src["name"], g("number") or a.get("OBJECTID")), "source": "arcgis:" + src["name"], "kind": "permit",
                            "jurisdiction": g("city") or src["jurisdiction"], "permitNumber": g("number"), "type": g("type"), "description": g("description"),
                            "address": g("address"), "valuation": g("valuation"), "contractor": g("contractor"), "applicant": g("applicant"), "status": g("status"),
                            "issuedDate": dt, "url": src.get("link", lu), "raw": {k: v for k, v in a.items() if v not in (None, "")}, "foundAt": today()})
            if not js.get("exceededTransferLimit") or not feats: break
            off += len(feats)
        if len(out) == n0: log("arcgis", src["name"], lu, "0 rows since", since, "on", d["dateField"])
    log("arcgis", src["name"], len(out)); return out
