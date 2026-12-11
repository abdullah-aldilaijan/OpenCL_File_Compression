"""Builds the collections report and CSV from collections_matrix.py results.

python -I collections_report.py <matrix.jsonl> <findings.html> <page-text.json> <out.html> <out.csv>

findings.html holds the <li> items for "What the runs show"; page-text.json holds "machine", "how_tested",
"reps" and "devnames" (device set -> full device names). Uses report_template.html without the .ocpk and
unit-scaling sections, which collections_matrix.py does not run. Prints the verification summary.
"""
import csv, json, os, re, sys
from collections import defaultdict

here = os.path.dirname(os.path.abspath(__file__))
src_path, find_path, text_path, out_html, out_csv = sys.argv[1:6]
rows = [json.loads(l) for l in open(src_path, encoding="utf-8")]
text = json.load(open(text_path, encoding="utf-8"))
findings = open(find_path, encoding="utf-8").read()
win_rows = [r for r in rows if r["mode"].startswith("win-")]
all_rows = rows
rows = [r for r in rows if not r["mode"].startswith("win-")]
ok = [r for r in rows if r["exit"] == 0 and "bytes" in r]
failed = [r for r in rows if r not in ok]
win_ok = [r for r in win_rows if r["exit"] == 0 and "bytes" in r]
for r in win_rows:
    if r not in win_ok or not r.get("entries_ok"):
        print("  WINDOWS ZIP PROBLEM", r["source"], r.get("error"), r.get("verify_error"), r.get("entries"))
ORDER = ["CPU", "GPU", "iGPU", "CPU_iGPU", "CPU_GPU", "iGPU_GPU", "ALL"]


def dev_of(mode):
    return mode.split("-")[1]


# Byte identity: at one chunk size, every device set must write the same archive.
groups = defaultdict(dict)
for r in ok:
    groups[(r["source"], r["chunk_kb"])][dev_of(r["mode"])] = (r["archive_crc"], r["bytes"])
mism = {k: v for k, v in groups.items() if len(set(v.values())) > 1}
inflate_bad = [r for r in ok if r.get("inflate_ok") is False]
verified = sum(1 for r in ok if r.get("inflate_ok"))
print(f"{len(rows)} runs, {len(failed)} failed, {verified} fully inflated, {len(inflate_bad)} inflate failures")
print(f"identity groups checked: {len(groups)}, mismatched: {len(mism)}")
for r in failed:
    print("  FAILED", r["source"], r["mode"], r.get("error"))
for k, v in mism.items():
    print("  DIFFER", k, v)
for r in inflate_bad:
    print("  INFLATE FAILED", r["source"], r["mode"], r.get("verify_error"))

# Page data in the shape report_template.html expects.
sources = []
for r in rows:
    if r["source"] not in [s["key"] for s in sources]:
        m = re.match(r"(Collection \d+)\s*-\s*(.*?)\s*-\s*[\d.]+\s*GB$", r["source"])
        m2 = re.match(r"(Collection \d+)\s*-\s*([\d.]+\s*GB)$", r["source"])  # "Collection 1 - 5.2 GB"
        label = f"{m.group(1)} ({m.group(2)})" if m else f"{m2.group(1)} ({m2.group(2)})" if m2 else r["source"]
        sources.append({"key": r["source"], "label": label, "bytes": r["src_bytes"], "files": r["src_files"],
                        "m": {}, "split": {}})
by_key = {s["key"]: s for s in sources}
for r in ok:
    s = by_key[r["source"]]
    s["m"][r["mode"]] = [r["wall"], r["mb_s"], r["saved_pct"]]
    if r.get("split"):
        s["split"][r["mode"]] = r["split"]
data = {"sources": sources, "units": {}, "runs": len(rows), "failed": len(failed), "verified": verified,
        "groups": len(groups), "mism": len(mism), "unit_runs": 0, "devnames": text.get("devnames", {})}

page = open(os.path.join(here, "report_template.html"), encoding="utf-8").read()
page = re.sub(r"<section>\s*<h2>\.ocpk speed by source</h2>.*?</section>\s*", "", page, flags=re.S)
# Unit scaling is not run here; its section's CSS display overrides `hidden`, so remove it.
page = re.sub(r'<section id="unitsSec">.*?</section>\s*', "", page, flags=re.S).replace(" renderUnits();", "")

# Windows' own ZIP (Explorer "Send to > Compressed (zipped) folder") against oclzip, per collection.
DEVLABEL = {"CPU": "CPU", "GPU": "GPU", "iGPU": "iGPU", "CPU_iGPU": "CPU + iGPU", "CPU_GPU": "CPU + GPU",
            "iGPU_GPU": "iGPU + GPU", "ALL": "ALL"}
if win_rows:
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    trs = []
    for s in sources:
        w = next((r for r in win_ok if r["source"] == s["key"]), None)
        best = max((r for r in ok if r["source"] == s["key"]), key=lambda r: r["mb_s"], default=None)
        if not w:
            trs.append(f"<tr><td>{esc(s['label'])}</td><td colspan='7' class='note'>not run or failed</td></tr>")
            continue
        kib = "1 MiB" if best and best["chunk_kb"] == 1024 else f"{best['chunk_kb']} KiB" if best else ""
        trs.append(
            f"<tr><td>{esc(s['label'])}</td><td class='num'>{w['wall']:,.1f} s</td><td class='num'>{w['mb_s']:,.0f}</td>"
            f"<td class='num'>{w['saved_pct']:.2f}%</td>"
            + (f"<td>{DEVLABEL.get(best['mode'].split('-')[1], '')}, {kib}</td><td class='num'>{best['mb_s']:,.0f}</td>"
               f"<td class='num'>{best['saved_pct']:.2f}%</td><td class='num'>{best['mb_s'] / w['mb_s']:,.1f}×</td>"
               if best else "<td colspan='4'></td>") + "</tr>")
    win_html = ("<section>\n  <h2>Against Windows' own ZIP</h2>\n  <p class=\"note\">Windows ZIP is Explorer's "
                "\"Send to &gt; Compressed (zipped) folder\", run once per source after all oclzip runs (time "
                "measured inside PowerShell, as in the original winbuiltin.py). Its check: the archive opens and holds one "
                "entry per source file. oclzip fastest is the quickest of every device set and chunk size above.</p>\n"
                "  <div class=\"scroll\"><table><thead><tr><th>Source</th><th style=\"text-align:right\">Windows ZIP time</th>"
                "<th style=\"text-align:right\">MB/s</th><th style=\"text-align:right\">Saved</th><th>oclzip fastest</th>"
                "<th style=\"text-align:right\">MB/s</th><th style=\"text-align:right\">Saved</th>"
                "<th style=\"text-align:right\">oclzip faster by</th></tr></thead><tbody>" + "".join(trs) +
                "</tbody></table></div>\n</section>\n\n")
    page = page.replace("<section>\n  <h2>Space saved by chunk size</h2>", win_html + "<section>\n  <h2>Space saved by chunk size</h2>")
# page-text.json may set "theme" ("dark" or "light"; default follows the viewer's system setting).
if text.get("theme") in ("dark", "light"):
    page = page.replace('<meta charset="utf-8">',
                        f'<meta charset="utf-8">\n<script>document.documentElement.dataset.theme="{text["theme"]}"</script>', 1)
# page-text.json may set "title" and "h1"; the defaults fit the 4-collection run.
page = page.replace("renderPack(); ", "").replace(
    "<title>oclzip Device Matrix</title>", f"<title>{text.get('title', 'oclzip Collections Matrix')}</title>")
page = page.replace("<h1>oclzip test matrix: every device combination</h1>",
                    f"<h1>{text.get('h1', 'oclzip test matrix: 4 collections, every device combination')}</h1>")
page = page.replace("so space saved depends only on the compressor and the chunk or block size.",
                    "so space saved depends only on the chunk size.")
page = (page.replace("/*DATA*/null", json.dumps(data, separators=(",", ":"))).replace("<!--FINDINGS-->", findings)
        .replace("<!--MACHINE-->", text.get("machine", "")).replace("<!--HOWTESTED-->", text.get("how_tested", ""))
        .replace("<!--REPS-->", text.get("reps", "one run per cell")))
open(out_html, "w", encoding="utf-8").write(page)
print("wrote", out_html, len(page), "bytes")


def share(split, kind):
    if not split:
        return ""
    for name, p in split.items():
        k = "CPU" if name.startswith("CPU") else "GPU" if re.search(r"NVIDIA|GeForce|Radeon RX|Arc A", name) else "iGPU"
        if k == kind:
            return p
    return 0.0


cpu_crc = {(r["source"], r["chunk_kb"]): r["archive_crc"] for r in ok if dev_of(r["mode"]) == "CPU"}
cols = ["collection", "files", "source_bytes", "device_set", "device_arg", "chunk_kib", "seconds", "mb_per_s",
        "archive_bytes", "space_saved_pct", "archive_crc32", "identical_to_cpu_zip", "fully_inflated_ok",
        "entry_count_ok", "limited_by", "share_cpu_pct", "share_gpu_pct", "share_igpu_pct", "warnings", "exit_code",
        "error", "finished_at"]
order = {k: i for i, k in enumerate(ORDER)}
with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(cols)
    for r in sorted(rows, key=lambda r: (r["source"], r["chunk_kb"], order.get(dev_of(r["mode"]), 99))):
        c = cpu_crc.get((r["source"], r["chunk_kb"]))
        w.writerow([r["source"], r["src_files"], r["src_bytes"], dev_of(r["mode"]), r["device"], r["chunk_kb"],
                    r["wall"], r.get("mb_s", ""), r.get("bytes", ""), r.get("saved_pct", ""), r.get("archive_crc", ""),
                    "" if c is None or "archive_crc" not in r else c == r["archive_crc"],
                    r.get("inflate_ok", ""), "", r.get("limited_by", ""), share(r.get("split"), "CPU"),
                    share(r.get("split"), "GPU"), share(r.get("split"), "iGPU"),
                    " | ".join(w for w in r.get("warnings", []) if not w.startswith("Packed:")),
                    r["exit"], " ".join(r.get("error", [])), r["time"]])
    for r in win_rows:
        w.writerow([r["source"], r["src_files"], r["src_bytes"], "Windows Explorer ZIP", "Send to > Compressed (zipped) folder",
                    "", r["wall"], r.get("mb_s", ""), r.get("bytes", ""), r.get("saved_pct", ""), "", "", "",
                    r.get("entries_ok", ""), "", "", "", "", "", r["exit"], " ".join(r.get("error", [])), r["time"]])
print("wrote", out_csv, len(rows) + len(win_rows), "rows")
