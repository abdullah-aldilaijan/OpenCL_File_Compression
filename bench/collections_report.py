"""Builds the collections report and CSV from collections_matrix.py's results.

python -I collections_report.py <matrix.jsonl> <findings.html> <page-text.json> <report.html> <results.csv>

findings.html holds the <li> items for "What the runs show"; page-text.json holds "machine",
"how_tested", "reps" and "devnames" (device set -> device names). Prints the run, failed, identity
group and mismatch counts; failed and mismatched must both be 0.
"""
import csv, json, os, sys
from collections import defaultdict

here = os.path.dirname(os.path.abspath(__file__))
path, find_path, text_path, out_html, out_csv = sys.argv[1:6]
rows = [json.loads(l) for l in open(path, encoding="utf-8")]
# A later run of the same (source, mode) replaces an earlier one.
last = {}
for r in rows:
    last[(r["source"], r["mode"])] = r
rows = list(last.values())


def good(r):
    return (r["exit"] == 0 and "bytes" in r and r.get("entries_ok") is not False
            and r.get("inflate_ok") is not False)


ocl = [r for r in rows if r["mode"].startswith("zip-")]
win = [r for r in rows if r["mode"] == "win-explorer-zip"]
failed = [r for r in ocl if not good(r)]
print(f"{len(ocl)} oclzip runs, {len(failed)} failed")
for r in failed:
    print("  FAILED", r["source"], r["mode"], r.get("error"), "entries_ok", r.get("entries_ok"), "inflate_ok", r.get("inflate_ok"))

# Identity: every device set at one chunk size must write the same archive.
groups = defaultdict(dict)
for r in ocl:
    if good(r):
        groups[(r["source"], r["chunk_kb"])][r["mode"].split("-")[1]] = r["archive_crc"]
mism = [(k, v) for k, v in groups.items() if len(set(v.values())) > 1]
multi = [k for k, v in groups.items() if len(v) > 1]
print(f"identity groups checked: {len(multi)}, mismatched: {len(mism)}")
for k, v in mism:
    print("  MISMATCH", k, v)
verified = sum(1 for r in ocl if r.get("inflate_ok"))
print(f"CPU ZIPs fully inflated: {verified}; ZIPs with the right number of entries: "
      f"{sum(1 for r in ocl if r.get('entries_ok'))} / {len(ocl)}")
for r in win:
    print(f"  Windows ZIP {r['source']}: exit {r['exit']}, entries_ok {r.get('entries_ok')}, "
          f"{r.get('seconds', '-')} s, {r.get('saved_pct', '-')}% saved", r.get("error", ""))

order = sorted({r["source"] for r in rows})
src = []
winmap = {}
for name in order:
    rs = [r for r in rows if r["source"] == name]
    any_r = rs[0]
    label = f"{name} ({any_r['src_files']:,} files)"
    m = {r["mode"]: [r["seconds"], r["mb_s"], r["saved_pct"]] for r in rs if good(r) or (r["mode"] == "win-explorer-zip" and r["exit"] == 0 and "bytes" in r)}
    split = {r["mode"]: r["split"] for r in rs if r["mode"].startswith("zip-") and r.get("split") and good(r)}
    src.append({"key": name, "label": label, "bytes": any_r["src_bytes"], "files": any_r["src_files"], "m": m, "split": split})
    oc = [r for r in rs if r["mode"].startswith("zip-") and good(r)]
    best = min(oc, key=lambda r: r["seconds"]) if oc else None
    w = next((r for r in rs if r["mode"] == "win-explorer-zip"), None)
    if w:
        ok = w["exit"] == 0 and "bytes" in w and w.get("entries_ok") is not False
        winmap[name] = {"ok": ok, "t": w.get("seconds"), "mbs": w.get("mb_s"), "saved": w.get("saved_pct"),
                        "err": " ".join(w.get("error", [])) if not ok else "",
                        "ocl": {"dev": best["mode"].split("-")[1], "chunk": f"{best['chunk_kb']}k", "t": best["seconds"],
                                "mbs": best["mb_s"], "saved": best["saved_pct"]} if best else None}

text = json.load(open(text_path, encoding="utf-8"))
data = {"sources": src, "runs": len(ocl), "failed": len(failed), "verified": verified, "groups": len(multi),
        "mism": len(mism), "winruns": len(win), "win": winmap, "devnames": text.get("devnames", {})}
page = open(os.path.join(here, "collections_template.html"), encoding="utf-8").read()
page = (page.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")))
        .replace("<!--FINDINGS-->", open(find_path, encoding="utf-8").read())
        .replace("<!--MACHINE-->", text.get("machine", "")).replace("<!--HOWTESTED-->", text.get("how_tested", ""))
        .replace("<!--REPS-->", text.get("reps", "one run per cell")))
# Optional wording for other data sets (e.g. SDRBench "datasets" rather than "collections").
unit = text.get("unit", "collection")
if "title" in text:
    page = page.replace("<title>oclzip Collections Matrix</title>", f"<title>{text['title']}</title>")
if "h1" in text:
    page = page.replace("<h1>oclzip test matrix: real folders on every device set</h1>", f"<h1>{text['h1']}</h1>")
if unit != "collection":
    page = (page.replace("for that collection.", f"for that {unit}.")
            .replace("<th>Collection</th>", f"<th>{unit.capitalize()}</th>"))
open(out_html, "w", encoding="utf-8").write(page)
print("wrote", out_html, len(page), "bytes")

# CSV: one row per run, with each device's share of the chunks (CPU, GPU, iGPU).
dn = text.get("devnames", {})
roles = [x for x in ("CPU", "GPU", "iGPU") if x in dn or x == "CPU"]


def role(name):
    if name.startswith("CPU"):
        return "CPU"
    if dn.get("iGPU") and dn["iGPU"].lower() in name.lower():
        return "iGPU"
    return "GPU"


def shares(r):
    if not r["mode"].startswith("zip-") or not good(r):
        return {}
    dset = r["mode"].split("-")[1]
    if dset in ("CPU", "GPU", "iGPU"):
        return {dset: 100.0}  # one device did all the work
    out = defaultdict(float)
    for n, p in (r.get("split") or {}).items():
        out[role(n)] += p
    return out


devnames = roles
with open(out_csv, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow([unit, "files", "source_bytes", "device_set", "device_arg", "chunk_kib", "seconds", "mb_s",
                "archive_bytes", "saved_pct", "archive_crc", "verified", "limited_by"] + [f"share_{n}_pct" for n in devnames])
    for r in sorted(rows, key=lambda r: (order.index(r["source"]), r["mode"] == "win-explorer-zip", r.get("chunk_kb") or 0)):
        if r["mode"] == "win-explorer-zip":
            dset = "Windows Explorer ZIP"
        else:
            dset = r["mode"].split("-")[1].replace("_", "+")
        if r["exit"] != 0 or "bytes" not in r:
            ver = "FAILED"
        elif r.get("inflate_ok"):
            ver = "fully inflated, CRCs and entry count OK"
        elif r.get("inflate_ok") is False or r.get("entries_ok") is False:
            ver = "FAILED"
        elif r.get("entries_ok"):
            ver = "entry count OK" + ("" if r["mode"] == "win-explorer-zip" else ", CRC compared across device sets")
        else:
            ver = ""
        sp = shares(r)
        w.writerow([r["source"], r["src_files"], r["src_bytes"], dset, r.get("device", ""), r.get("chunk_kb") or "",
                    r.get("seconds", ""), r.get("mb_s", ""), r.get("bytes", ""), r.get("saved_pct", ""),
                    r.get("archive_crc", ""), ver, r.get("limited_by", "")] + [sp.get(n, "") for n in devnames])
print("wrote", out_csv)
