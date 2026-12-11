"""Export the winning-mode map data (per platform, workload and chunk size) to winmap_data.json.

Usage: python export_winmap_data.py <results_dir> winmap_data.json
Same rules as make_fig_winmap.py: winner = fastest of CPU / CPU+GPU / GPU per cell.
"""
import csv, json, os, sys
from collections import defaultdict

ROOT, OUT = sys.argv[1], sys.argv[2]
PLATFORMS = [
    ("i7 / RTX 2070 SUPER", "collections_i7-10700K_RTX2070SUPER", "sdrbench_i7-10700K_RTX2070SUPER"),
    ("i9 / RTX 5060 Laptop", "collections_i9-13900H_RTX5060-Laptop", "sdrbench_i9-13900H_RTX5060-Laptop"),
    ("Ryzen 9 / RTX 5090", "collections_Ryzen9-9950X3D_RTX5090", "sdrbench_Ryzen9-9950X3D_RTX5090"),
]
SDR = [("QMCPACK", 0.6), ("Brown-Samples", 0.8), ("XGC", 3.1), ("EXAALT", 4.4), ("NSTX-GPI", 4.4), ("NYX", 6.4),
       ("EXAFEL", 10.4), ("SCALE-LETKF", 13.5), ("NWChem", 19.4), ("CESM-ATM", 26.3), ("Basilisk-Turbulence", 46.2),
       ("S3D", 55.0), ("Hurricane-ISABEL", 93.2), ("Miranda", 118.1), ("HACC", 150.2)]
COLL = [("Collection 1", 5.6), ("Collection 2", 16.4), ("Collection 3", 63.9), ("Collection 4", 110.8)]
CHUNKS = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024]
MODE = {"CPU": "CPU", "GPU": "GPU", "CPU_GPU": "HYB", "CPU+GPU": "HYB", "CPU + GPU": "HYB", "Windows Explorer ZIP": "WIN"}


def load(folder):
    path = next(os.path.join(ROOT, folder, f) for f in os.listdir(os.path.join(ROOT, folder))
                if f.startswith("results") and f.endswith(".csv"))
    data = defaultdict(dict)
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        name = (r.get("collection") or r.get("dataset")).strip()
        name = name.split(" - ")[0] if name.startswith("Collection") else name.lower()
        mode = MODE[r["device_set"]]
        mbs = float(r.get("mb_per_s") or r.get("mb_s"))
        data[name]["WIN" if mode == "WIN" else (mode, int(r["chunk_kib"]))] = mbs
    return data


rows = [(n, gb, n.lower()) for n, gb in SDR] + [(n, gb, n) for n, gb in COLL]
out = {"chunks": CHUNKS, "rows": [{"label": n, "gb": gb} for n, gb, _ in rows], "platforms": []}
for title, rw, sd in PLATFORMS:
    data = load(rw)
    data.update(load(sd))
    plat = {"title": title, "cells": [], "best": [], "best_idx": [], "expl": []}
    for _, _, key in rows:
        d = data[key]
        winners = [max(("CPU", "HYB", "GPU"), key=lambda m: d[(m, c)]) for c in CHUNKS]
        speeds = [d[(w, c)] for w, c in zip(winners, CHUNKS)]
        j = max(range(len(CHUNKS)), key=lambda k: speeds[k])
        plat["cells"].append(winners)
        plat["best"].append(speeds[j])
        plat["best_idx"].append(j)
        plat["expl"].append(d["WIN"])
    out["platforms"].append(plat)
json.dump(out, open(OUT, "w"), indent=1)
for p in out["platforms"]:
    sdr = [w for row in p["cells"][:15] for w in row]
    print(p["title"], {m: sdr.count(m) for m in ("CPU", "HYB", "GPU")})
