import re,io,json
from feeds.common import get,log,save
from bs4 import BeautifulSoup
from urllib.parse import urljoin
def main():
    B="https://www.ogdencity.gov"; out={}
    r=get(B+"/sitemap.xml",delay=10); urls=re.findall(r"<loc>(.*?)</loc>",r.text) if r else []
    c=[u for u in urls if re.search(r"permit|building",u,re.I)]; out["sitemap"]=[len(urls)]+c[:60]
    pages=[u for u in c if re.search(r"permit.*record|issued.*permit|record.*permit",u,re.I)] or [u for u in c if re.search("permit",u,re.I)][:4]
    links=[]
    for p in pages[:4]:
        r=get(p,delay=10)
        if not r: continue
        L=[(a.get_text(" ",strip=True),urljoin(p,a["href"])) for a in BeautifulSoup(r.text,"html.parser").find_all("a",href=True) if "DocumentCenter" in a["href"] or re.search("20(25|26)",a.get_text())]
        out[p]=L[:60]; links+=L
    M="january february march april may june july august september october november december".split()
    def k(x):
        m=re.search("("+"|".join(M)+r")\D{0,3}(20\d\d)",(x[0]+" "+x[1]).lower()); return (int(m.group(2)),M.index(m.group(1))) if m else (0,0)
    links.sort(key=k,reverse=True); out["newest"]=links[:6]
    if links and k(links[0])[0]:
        from pypdf import PdfReader
        r=get(links[0][1],delay=10,timeout=120)
        if r:
            pdf=PdfReader(io.BytesIO(r.content)); out["pages"]=len(pdf.pages); out["bytes"]=len(r.content)
            t=[ (p.extract_text() or "") for p in pdf.pages]
            mask=lambda s: re.sub(r"\(?\d{3}\)?[ -]\d{3}-\d{4}","PHONE",re.sub(r"[\w.+-]+@[\w.-]+","EMAIL",s))
            hit=[i for i,x in enumerate(t) if re.search(r"Classification:\s*New",x)][:3]
            out["records"]=[mask(t[i]) for i in hit]; out["classes"]=sorted({m for x in t for m in re.findall(r"Work Classification:\s*(.*)",x)})
            out["perpage"]=[len(re.findall("Permit No",x)) for x in t][:20]
    save("state/debug.json",out); log("done")
