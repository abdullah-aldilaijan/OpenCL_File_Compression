"""Generate the winning-mode map (Fig. sdrmap) as TikZ, plus an SVG preview.

Rows: the 15 SDRBench datasets (by size) followed by Collections 1-4.
Right of each panel: best oclzip MB/s (fastest cell) and Windows Explorer ZIP MB/s.

Usage: python make_fig_winmap.py <results_dir> <out.tex> [preview.svg]
"""
import csv, os, sys
from collections import defaultdict

ROOT = sys.argv[1]
PLATFORMS = [  # (title, real-world folder, SDRBench folder)
    ("i7 / RTX 2070 SUPER", "collections_i7-10700K_RTX2070SUPER", "sdrbench_i7-10700K_RTX2070SUPER"),
    ("i9 / RTX 5060 Laptop", "collections_i9-13900H_RTX5060-Laptop", "sdrbench_i9-13900H_RTX5060-Laptop"),
    ("Ryzen 9 / RTX 5090", "collections_Ryzen9-9950X3D_RTX5090", "sdrbench_Ryzen9-9950X3D_RTX5090"),
]
SDR = [("QMCPACK", 0.6), ("Brown-Samples", 0.8), ("XGC", 3.1), ("EXAALT", 4.4), ("NSTX-GPI", 4.4), ("NYX", 6.4),
       ("EXAFEL", 10.4), ("SCALE-LETKF", 13.5), ("NWChem", 19.4), ("CESM-ATM", 26.3), ("Basilisk-Turbulence", 46.2),
       ("S3D", 55.0), ("Hurricane-ISABEL", 93.2), ("Miranda", 118.1), ("HACC", 150.2)]
LABEL = {"Basilisk-Turbulence": "Basilisk-Turb."}
COLL = [("Collection 1", 5.6), ("Collection 2", 16.4), ("Collection 3", 63.9), ("Collection 4", 110.8)]  # GB (decimal)
CHUNKS = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024]
MODE = {"CPU": "CPU", "GPU": "GPU", "CPU_GPU": "HYB", "CPU+GPU": "HYB", "CPU + GPU": "HYB", "Windows Explorer ZIP": "WIN"}


def load(folder):
    path = next(os.path.join(ROOT, folder, f) for f in os.listdir(os.path.join(ROOT, folder))
                if f.startswith("results") and f.endswith(".csv"))
    data = defaultdict(dict)  # workload -> {(mode, chunk) or "WIN": MB/s}
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        name = (r.get("collection") or r.get("dataset")).strip()
        name = name.split(" - ")[0] if name.startswith("Collection") else name.lower()
        mode = MODE[r["device_set"]]
        mbs = float(r.get("mb_per_s") or r.get("mb_s"))
        data[name]["WIN" if mode == "WIN" else (mode, int(r["chunk_kib"]))] = mbs
    return data


rows = [(LABEL.get(n, n), gb, n.lower()) for n, gb in SDR] + [(n, gb, n) for n, gb in COLL]
NSDR = len(SDR)
RP, CW, CH, CP = 0.30, 0.30, 0.27, 0.33   # row pitch, cell width/height, cell pitch (cm)
PANEL = 5.05                               # panel pitch
BEST_X, WIN_X = 4.21, 4.75                 # right edges of the two number columns
GAP = 0.18                                 # extra space before the collections


CAPTION = (r"\caption{Fastest execution mode for every workload and chunk size on each platform (one run per cell). "
           r"The 15 SDRBench datasets are sorted by size, smallest at the top, followed by real-world Collections~1--4 below the line; "
           r"columns are the 11 chunk sizes from 1~KiB to 1~MiB. The dot marks the fastest cell of each row. "
           r"At the right of each panel, \emph{best} is that cell's throughput and \emph{Expl.} is the throughput of "
           r"Windows Explorer's built-in ZIP on the same workload (MB/s). Sizes are in decimal GB.}")


def row_top(i):
    return -RP * i - (GAP if i >= NSDR else 0.0)


def fmt(v):
    return f"{round(v):,}"


tex, svg = [], []
S = 40  # SVG px per cm
OX, OY = 3.3, 0.9  # SVG origin offset (cm)
def sx(x): return (x + OX) * S
def sy(y): return (-y + OY) * S
SVGCOL = {"CPU": "#3A6EA5", "HYB": "#C0507F", "GPU": "#5A9E6F"}
wins = []
tex += [r"\begin{figure*}[t]", r"\centering", r"\begin{tikzpicture}[x=1cm, y=1cm]"]
for p, (title, rw, sd) in enumerate(PLATFORMS):
    data = load(rw)
    data.update(load(sd))
    x0 = p * PANEL
    mid = x0 + (len(CHUNKS) * CP - (CP - CW)) / 2
    tex.append(rf"\node[font=\footnotesize, anchor=south] at ({mid:.3f},0.30) {{{title}}};")
    tex.append(rf"\node[font=\tiny\bfseries, anchor=south east, align=right] at ({x0 + BEST_X + 0.04:.3f},0.00) {{best\\MB/s}};")
    tex.append(rf"\node[font=\tiny\bfseries, anchor=south east, align=right] at ({x0 + WIN_X + 0.04:.3f},0.00) {{Expl.\\MB/s}};")
    svg.append(f'<text x="{sx(mid):.1f}" y="{sy(0.45):.1f}" font-size="11" text-anchor="middle">{title}</text>')
    svg.append(f'<text x="{sx(x0 + BEST_X):.1f}" y="{sy(0.05):.1f}" font-size="7" font-weight="bold" text-anchor="end">best MB/s</text>')
    svg.append(f'<text x="{sx(x0 + WIN_X + 0.1):.1f}" y="{sy(0.18):.1f}" font-size="7" font-weight="bold" text-anchor="end">Expl.</text>')
    cnt = defaultdict(int)
    for i, (label, gb, key) in enumerate(rows):
        d = data[key]
        y = row_top(i) - RP
        best = (-1, None)
        for j, c in enumerate(CHUNKS):
            m = max(("CPU", "HYB", "GPU"), key=lambda k: d[(k, c)])
            if i < NSDR:
                cnt[m] += 1
            if d[(m, c)] > best[0]:
                best = (d[(m, c)], j)
            cx = x0 + j * CP
            tex.append(rf"\fill[c{m}] ({cx:.3f},{y:.3f}) rectangle ++({CW:.3f},{CH:.3f});")
            svg.append(f'<rect x="{sx(cx):.1f}" y="{sy(y + CH):.1f}" width="{CW * S:.1f}" height="{CH * S:.1f}" fill="{SVGCOL[m]}"/>')
        dx, dy = x0 + best[1] * CP + CW / 2, y + CH / 2
        tex.append(rf"\fill[white] ({dx:.3f},{dy:.3f}) circle (0.075);")
        tex.append(rf"\fill[black] ({dx:.3f},{dy:.3f}) circle (0.05);")
        tex.append(rf"\node[font=\tiny, anchor=east] at ({x0 + BEST_X:.3f},{dy:.3f}) {{{fmt(best[0])}}};")
        tex.append(rf"\node[font=\tiny, anchor=east] at ({x0 + WIN_X:.3f},{dy:.3f}) {{{fmt(d['WIN'])}}};")
        svg.append(f'<circle cx="{sx(dx):.1f}" cy="{sy(dy):.1f}" r="{0.075 * S:.1f}" fill="white"/><circle cx="{sx(dx):.1f}" cy="{sy(dy):.1f}" r="{0.05 * S:.1f}" fill="black"/>')
        for xx, v in ((BEST_X, best[0]), (WIN_X, d["WIN"])):
            svg.append(f'<text x="{sx(x0 + xx):.1f}" y="{sy(dy - 0.07):.1f}" font-size="7" text-anchor="end">{fmt(v)}</text>')
    wins.append((title, dict(cnt)))
    ybot = row_top(len(rows) - 1) - RP
    for j, c in enumerate(CHUNKS):
        if j % 2 == 0:
            lab = "1K" if c == 1024 else str(c)
            tex.append(rf"\node[font=\tiny, anchor=north] at ({x0 + j * CP + CW / 2:.3f},{ybot - 0.02:.3f}) {{{lab}}};")
            svg.append(f'<text x="{sx(x0 + j * CP + CW / 2):.1f}" y="{sy(ybot - 0.25):.1f}" font-size="7" text-anchor="middle">{lab}</text>')
    tex.append(rf"\node[font=\scriptsize, anchor=north] at ({mid:.3f},{ybot - 0.24:.3f}) {{Chunk size (KiB)}};")
    svg.append(f'<text x="{sx(mid):.1f}" y="{sy(ybot - 0.55):.1f}" font-size="9" text-anchor="middle">Chunk size (KiB)</text>')

# Row labels and the separator between SDRBench and the collections.
tex.append(r"\node[font=\scriptsize\bfseries, anchor=south east] at (-0.05,0.00) {Workload (GB)};")
svg.append(f'<text x="{sx(-0.05):.1f}" y="{sy(0.05):.1f}" font-size="9" font-weight="bold" text-anchor="end">Workload (GB)</text>')
for i, (label, gb, _) in enumerate(rows):
    dy = row_top(i) - RP + CH / 2
    tex.append(rf"\node[font=\scriptsize, anchor=east] at (-0.05,{dy:.3f}) {{{label} ({gb})}};")
    svg.append(f'<text x="{sx(-0.05):.1f}" y="{sy(dy - 0.08):.1f}" font-size="9" text-anchor="end">{label} ({gb})</text>')
ysep = row_top(NSDR) + GAP / 2 - 0.015
right = 2 * PANEL + WIN_X
tex.append(rf"\draw[gray!60, line width=0.4pt] (-2.9,{ysep:.3f}) -- ({right:.3f},{ysep:.3f});")
svg.append(f'<line x1="{sx(-2.9):.1f}" y1="{sy(ysep):.1f}" x2="{sx(right):.1f}" y2="{sy(ysep):.1f}" stroke="#aaa" stroke-width="0.8"/>')

# Legend.
ybot = row_top(len(rows) - 1) - RP
ly = ybot - 0.95
lx = right / 2 - 4.6
for k, (col, text) in enumerate((("cCPU", "CPU-only"), ("cHYB", "CPU+GPU"), ("cGPU", "GPU-only"))):
    tex.append(rf"\fill[{col}] ({lx + 1.9 * k:.3f},{ly - 0.1:.3f}) rectangle ++(0.25,0.2);")
    tex.append(rf"\node[font=\scriptsize, anchor=west] at ({lx + 1.9 * k + 0.3:.3f},{ly:.3f}) {{{text}}};")
    svg.append(f'<rect x="{sx(lx + 1.9 * k):.1f}" y="{sy(ly + 0.1):.1f}" width="10" height="8" fill="{SVGCOL[col[1:]]}"/><text x="{sx(lx + 1.9 * k + 0.3):.1f}" y="{sy(ly - 0.08):.1f}" font-size="9">{text}</text>')
tex.append(rf"\fill[white] ({lx + 5.82:.3f},{ly:.3f}) circle (0.075);")
tex.append(rf"\fill[black] ({lx + 5.82:.3f},{ly:.3f}) circle (0.05);")
tex.append(rf"\node[font=\scriptsize, anchor=west] at ({lx + 6.0:.3f},{ly:.3f}) {{fastest cell}};")
svg.append(f'<circle cx="{sx(lx + 5.82):.1f}" cy="{sy(ly):.1f}" r="2" fill="black"/><text x="{sx(lx + 6.0):.1f}" y="{sy(ly - 0.08):.1f}" font-size="9">fastest cell</text>')
tex.append(r"\end{tikzpicture}")
tex.append(CAPTION)
tex.append(r"\label{fig:sdrmap}"); tex.append(r"\end{figure*}")

open(sys.argv[2], "w", encoding="utf-8").write("\n".join(tex) + "\n")
if len(sys.argv) > 3:
    w, h = (right + OX + 0.3) * S, (-ly + OY + 0.5) * S
    open(sys.argv[3], "w", encoding="utf-8").write(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" font-family="Times New Roman">'
        f'<rect width="100%" height="100%" fill="white"/>' + "".join(svg) + "</svg>")
print("SDRBench wins per platform:", wins)
print(f"total width ~ {right + 2.9:.2f} cm (IEEE \\textwidth = 18.1 cm)")
