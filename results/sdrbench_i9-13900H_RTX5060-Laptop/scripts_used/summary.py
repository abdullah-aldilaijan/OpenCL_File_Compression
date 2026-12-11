import json, sys
from collections import defaultdict
rows=[json.loads(l) for l in open(sys.argv[1],encoding="utf-8")]
by=defaultdict(list)
for r in rows: by[r["source"]].append(r)
print(f"{'dataset':20} {'GB':>6} {'files':>5} | {'fastest':18} {'MB/s':>6} {'sv%':>5} | {'CPU best':>8} {'GPU best':>8} {'C+G best':>8} | {'win MB/s':>8} {'win sv%':>7} x | sv1k sv1M | GPUshare@4k,64k")
for s,rs in sorted(by.items()):
    z=[r for r in rs if r["mode"].startswith("zip-") and r["exit"]==0]
    w=[r for r in rs if r["mode"].startswith("windows")]
    f=max(z,key=lambda r:r["mb_s"])
    best={d:max((r["mb_s"] for r in z if r["mode"].split("-")[1]==d),default=0) for d in ["CPU","GPU","CPU_GPU"]}
    sv={r["mode"].split("-")[2]:r["saved_pct"] for r in z}
    sh=[]
    for kb in ["4k","64k"]:
        r=[r for r in z if r["mode"]==f"zip-CPU_GPU-{kb}"]
        if r and r[0].get("split"): sh.append(round(sum(p for n,p in r[0]["split"].items() if not n.startswith("CPU")),1))
    ws=f"{w[0]['mb_s']:8.1f} {w[0]['saved_pct']:7.2f} {f['mb_s']/w[0]['mb_s']:4.0f}" if w and w[0]["exit"]==0 else f"{'exit '+str(w[0]['exit']) if w else '-':>21}"
    print(f"{s:20} {f['src_bytes']/1e9:6.1f} {f['src_files']:5} | {f['mode']:18} {f['mb_s']:6.0f} {f['saved_pct']:5.1f} | {best['CPU']:8.0f} {best['GPU']:8.0f} {best['CPU_GPU']:8.0f} | {ws} | {sv.get('1k',0):4.1f} {sv.get('1024k',0):4.1f} | {sh} {f.get('limited_by','')[:40]}")
