"""Report and CSV for collections_matrix.py.

python -I collections_report.py <matrix.jsonl> <findings.html> <page-text.json> <report.html> <results.csv>

findings.html holds the <li> items for "What the runs show"; page-text.json holds "machine",
"how_tested", "reps" and "devnames" (device set -> full device names). Prints the run, failed,
identity-group and mismatched counts: failed and mismatched must both be 0.
"""
import csv, json, os, re, sys
from collections import defaultdict

here = os.path.dirname(os.path.abspath(__file__))
src_path, find_path, text_path, out_html, out_csv = sys.argv[1:6]
rows = [json.loads(l) for l in open(src_path, encoding="utf-8")]
DORDER = ["CPU", "GPU", "CPU_GPU", "iGPU", "CPU_iGPU", "iGPU_GPU", "ALL"]


def order(r):  # collection by name; oclzip runs by chunk size and device set; Windows' ZIP last
    if r["mode"].startswith("windows-"):
        return (r["source"], 1, 0, 0)
    _, dev, kb = r["mode"].split("-")
    return (r["source"], 0, int(kb[:-1]), DORDER.index(dev) if dev in DORDER else 99)


rows.sort(key=order)
text = json.load(open(text_path, encoding="utf-8"))
findings = open(find_path, encoding="utf-8").read()

zip_rows = [r for r in rows if r["mode"].startswith("zip-")]
win_rows = [r for r in rows if r["mode"].startswith("windows-")]
ok = [r for r in rows if r["exit"] == 0 and "bytes" in r]
failed = [r for r in rows if r not in ok]

# Identity: every device set at one chunk size must write the same bytes.
crc = defaultdict(dict)
for r in ok:
    if r["mode"].startswith("zip-"):
        _, dev, kb = r["mode"].split("-")
        crc[(r["source"], kb)][dev] = (r["archive_crc"], r["bytes"])
mism = {k for k, v in crc.items() if len(set(v.values())) > 1}
inflated = sum(1 for r in ok if r.get("inflate_ok"))
bad_inflate = [r for r in ok if r.get("inflate_ok") is False]
win_ok = sum(1 for r in ok if r.get("entries_ok") and r["mode"].startswith("windows-"))

print(f"{len(zip_rows)} oclzip runs, {len(win_rows)} Windows ZIP runs, failed: {len(failed)}")
for r in failed:
    print("  FAILED", r["source"], r["mode"], r.get("error"))
print(f"identity groups checked: {len(crc)}, mismatched: {len(mism)}")
for k in sorted(mism):
    print("  MISMATCH", k, crc[k])
print(f"CPU ZIPs fully inflated: {inflated} (failed: {len(bad_inflate)}); Windows ZIPs with every file: {win_ok}/{len(win_rows)}")


def label(name, files):
    m = re.match(r"(.*?)\s*-\s*[\d.]+\s*GB$", name)
    return f"{m.group(1) if m else name} ({files:,} files)"


sources = []
for name in dict.fromkeys(r["source"] for r in rows):
    rs = [r for r in ok if r["source"] == name]
    if not rs:
        continue
    s = {"key": name, "label": label(name, rs[0]["src_files"]), "bytes": rs[0]["src_bytes"], "files": rs[0]["src_files"],
         "m": {r["mode"]: [r["wall"], r["mb_s"], r["saved_pct"]] for r in rs if r["mode"].startswith("zip-")},
         "split": {r["mode"]: r["split"] for r in rs if r.get("split")}}
    w = [r for r in rs if r["mode"].startswith("windows-")]
    if w:
        s["win"] = [w[0]["wall"], w[0]["mb_s"], w[0]["saved_pct"], w[0].get("entries"), w[0].get("methods")]
    sources.append(s)

data = {"sources": sources, "runs": len(zip_rows), "failed": len(failed), "verified": inflated, "groups": len(crc),
        "mism": len(mism), "win_runs": len(win_rows), "win_ok": win_ok, "devnames": text.get("devnames", {})}
page = open(os.path.join(here, "collections_template.html"), encoding="utf-8").read()
page = (page.replace("/*DATA*/null", json.dumps(data, separators=(",", ":"))).replace("<!--FINDINGS-->", findings)
        .replace("<!--MACHINE-->", text.get("machine", "")).replace("<!--HOWTESTED-->", text.get("how_tested", ""))
        .replace("<!--REPS-->", text.get("reps", "one run per cell")))
for old, new in text.get("replace", {}).items():  # optional wording changes, e.g. "collection" -> "dataset"
    page = page.replace(old, new)
open(out_html, "w", encoding="utf-8").write(page)

# CSV: one row per run.
names = text.get("devnames", {})
SET = {"CPU": "CPU", "GPU": "GPU", "CPU_GPU": "CPU + GPU", "iGPU": "iGPU", "CPU_iGPU": "CPU + iGPU", "iGPU_GPU": "iGPU + GPU", "ALL": "ALL"}


def kind(dev_name):
    if dev_name.startswith("CPU"):
        return "CPU"
    if IGPU_HINT and IGPU_HINT.lower() in dev_name.lower():
        return "iGPU"
    return "GPU"


IGPU_HINT = os.environ.get("MATRIX_IGPU", "")
share_cols = ["CPU", "GPU"] + (["iGPU"] if any("iGPU" in r["mode"] or r["mode"].startswith("zip-ALL") for r in rows) else [])
with open(out_csv, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow([text.get("first_col", "collection"), "files", "source_bytes", "device_set", "devices", "chunk_kib", "seconds", "mb_s", "archive_bytes",
                "saved_pct", "archive_crc", "verified", "limited_by"] + [f"share_{c}_pct" for c in share_cols] + ["exit", "error"])
    for r in rows:
        good = r in ok
        if r["mode"].startswith("windows-"):
            dset, devs, kb = "Windows Explorer ZIP", "Explorer (zipfldr.dll)", ""
            meth = {8: "Deflate", 9: "Deflate64", 0: "Stored"}
            ver = (f"opens; {r.get('entries')} entries for {r['src_files']} files; method "
                   + "/".join(meth.get(m, str(m)) for m in r.get("methods", []))) if good else ""
            shares = [""] * len(share_cols)
        else:
            _, dev, kbs = r["mode"].split("-")
            dset, devs, kb = SET.get(dev, dev), r.get("device", ""), r.get("chunk_kib", kbs[:-1])
            if not good:
                ver = ""
            elif r.get("inflate_ok"):
                ver = "fully inflated, every CRC OK"
            elif (r["source"], kbs) in mism:
                ver = "MISMATCH across device sets"
            elif len(crc[(r["source"], kbs)]) > 1:
                ver = "byte-identical to the other device sets"
            else:
                ver = "not compared yet"
            sp = r.get("split") or ({devs: 100.0} if good else {})
            tot = defaultdict(float)
            for n, p in sp.items():
                tot[kind(n)] += p
            shares = [round(tot[c], 1) if good else "" for c in share_cols]
        w.writerow([r["source"], r["src_files"], r["src_bytes"], dset, devs, kb, r.get("wall"), r.get("mb_s", ""), r.get("bytes", ""),
                    r.get("saved_pct", ""), r.get("archive_crc", ""), ver, r.get("limited_by", "")] + shares
                   + [r["exit"], " | ".join(r.get("error", []) or [])])
print("wrote", out_html, "and", out_csv)
