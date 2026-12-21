"""One-time backfill (Dan, Dec 21 2026: lead finder for 50): every 2026 permit list of Ogden, Riverton and Orem -> contractors."""
import json,re,datetime
from feeds import common, candidates as C, pdfreports as P
def main():
    common.PROBE=True; src=common.load("sources.json",{}); rows={}; info={}
    real=common.load; 
    P.load=lambda n,d: {} if n=="state/pdf_seen.json" else real(n,d)
    for s in src["pdf"]:
        if s["name"] not in("ogden",): continue
        s=dict(s,maxFiles=23 if s["name"]!="orem" else 40)
        if s["name"]=="orem":
            g=P.guess_urls; P.guess_urls=lambda x,back=2:g(x,11)
        common.ERRS.clear(); items=P.pull(s); info[s["name"]]=[i["url"] for i in items]; info["errs"]=common.ERRS[:10]
        for it in items:
            for raw,p,what in C.permit_names(it):
                if p.get("date","")<"2025-01-01": continue
                k=C.norm(raw); r=rows.setdefault(k,{"company":raw,"phone":"","jobs":[]})
                r["phone"]=r["phone"] or p.get("phone","")
                r["jobs"].append({"d":p["date"],"what":what[:130],"val":p.get("valuation",""),"at":p.get("address",""),"city":it["jurisdiction"],"permit":p.get("permit",""),"url":it["url"]})
    common.save("state/debug.json",{"info":info,"rows":list(rows.values())}); common.log("rows",len(rows))
