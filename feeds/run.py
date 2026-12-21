"""Run every feed in sources.json and write data/latest.json (rolling 45 days) and data/YYYY-MM-DD.json (today's new items).
The DanMan Leads routines (Lead Finder, Permit Watch) read data/latest.json instead of spending web searches."""
import sys, json, datetime, traceback
from .common import load, save, log, today, left
from . import common, pmn, arcgis, pdfreports, accela, socrata, candidates

def main(mode="daily"):
    src = load("sources.json", {})
    if mode == "debug":
        from tools import debug; debug.main(); return
    if mode == "discover": pmn.discover(); return
    if mode == "probe":  # Dec 20 2026: run only the permit sources (no PMN, nothing saved to data/), for testing a source fix in 2 minutes
        common.PROBE = True; rep = {}
        for kind, mod in (("arcgis", arcgis), ("pdf", pdfreports), ("socrata", socrata)):
            for s in src.get(kind, []):
                common.ERRS.clear()
                try: items = mod.pull(s); rep[kind + ":" + s["name"]] = {"items": len(items), "errors": list(dict.fromkeys(common.ERRS))[:6], "sample": items[:2]}
                except Exception as e: rep[kind + ":" + s["name"]] = {"error": repr(e)[:300]}; traceback.print_exc()
        save("state/probe.json", rep); log("probe", json.dumps(rep)[:3000]); return
    new, report = [], {}
    if not load("state/pmn_bodies.json", {}).get("complete"): pmn.discover(batch=900)  # first weeks: keep mapping Utah public bodies
    def run(name, fn):
        # Dec 20 2026: a source that brings back nothing because it was blocked, unreachable or answered with an error is reported
        # as failed with the reason (it used to say ok with 0 items, so a dead source looked healthy)
        common.ERRS.clear()
        try:
            items = fn(); new.extend(items); report[name] = {"items": len(items), "ok": True}
            if not items and common.ERRS: report[name] = {"items": 0, "ok": False, "error": " | ".join(dict.fromkeys(common.ERRS))[:300]}
        except Exception as e: report[name] = {"ok": False, "error": str(e)[:300]}; traceback.print_exc()
    # fast sources first; PMN (slowest) gets whatever time is left, capped
    for s in src.get("arcgis", []): run("arcgis:" + s["name"], lambda s=s: arcgis.pull(s))
    for s in src.get("pdf", []): run("pdf:" + s["name"], lambda s=s: pdfreports.pull(s))
    for s in src.get("accela", []): run("accela:" + s["name"], lambda s=s: accela.pull(s))
    for s in src.get("socrata", []): run("socrata:" + s["name"], lambda s=s: socrata.pull(s))
    if src.get("pmn", {}).get("on", True): run("pmn", pmn.daily)
    log("minutes left:", round(left() / 60))
    latest = load("data/latest.json", {"items": []})
    keep = (datetime.date.today() - datetime.timedelta(days=45)).isoformat()
    byid = {i["id"]: i for i in latest.get("items", []) if i.get("foundAt", "") >= keep}
    fresh = [i for i in new if i["id"] not in byid]
    for i in new: byid[i["id"]] = i  # re-read items replace older copies
    save("data/latest.json", {"updated": datetime.datetime.utcnow().isoformat() + "Z", "report": report, "newToday": len(fresh),
                              "items": sorted(byid.values(), key=lambda x: x.get("foundAt", ""), reverse=True)})
    save(f"data/{today()}.json", {"report": report, "items": fresh})
    health = load("state/health.json", {})
    for name, r in report.items():
        h = health.setdefault(name, {})
        if r.get("ok") and r.get("items"): h["lastItems"] = today(); h["lastCount"] = r["items"]; h.pop("error", None)
        if not r.get("ok"): h["lastError"] = today(); h["error"] = r.get("error", "")
        h["lastRun"] = today()
    stale = []
    live = set(report)
    for name, h in health.items():
        if name not in live: continue  # a source taken out of sources.json is no longer reported
        limit = 40 if name.startswith("pdf:") else 10   # monthly reports get 40 days, daily sources 10
        last = h.get("lastItems") or "2026-11-01"
        if (datetime.date.today() - datetime.date.fromisoformat(last)).days > limit: stale.append({"source": name, "lastItems": h.get("lastItems", "never"), "error": h.get("error", "")})
    save("state/health.json", health)
    save("data/health.json", {"updated": today(), "stale": stale, "sources": health})
    if stale: log("STALE SOURCES:", json.dumps(stale))
    try: candidates.build()
    except Exception: traceback.print_exc()
    log("done", json.dumps(report), "new:", len(fresh))

if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else "daily")
