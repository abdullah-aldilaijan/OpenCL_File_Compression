"""Build the COE-509 final presentation (oclzip CPU/GPU characterization) with python-pptx.

Usage: python make_deck.py out.pptx
"""
import sys
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.enum.chart import XL_AXIS_CROSSES
from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

OUT = sys.argv[1]

# Palette: the paper's figure colors carry through the deck (CPU blue, combined magenta, GPU green).
NAVY = RGBColor(0x17, 0x20, 0x2C)
INK = RGBColor(0x1F, 0x29, 0x33)
MUTED = RGBColor(0x5B, 0x66, 0x75)
TINT = RGBColor(0xEE, 0xF2, 0xF6)
LINE = RGBColor(0xD5, 0xDB, 0xE3)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CPU = RGBColor(0x3A, 0x6E, 0xA5)
HYB = RGBColor(0xC0, 0x50, 0x7F)
GPU = RGBColor(0x5A, 0x9E, 0x6F)
AMBER = RGBColor(0xE8, 0xA8, 0x38)
SOFT = RGBColor(0xB8, 0xC4, 0xD2)  # light text on navy
HEAD, BODY = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def text(slide, x, y, w, h, runs, size=16, color=INK, bold=False, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False, name=None, space_after=0):
    """runs: str, or list of paragraphs; each paragraph a str or list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        for seg in ([(para, {})] if isinstance(para, str) else para):
            t, o = seg
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", italic)
            f.color.rgb = o.get("color", color)
    return tb


def box(slide, x, y, w, h, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE, line=None, radius=0.08, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def badge(slide, x, y, d, fill, label, size=16, color=WHITE):
    c = box(slide, x, y, d, d, fill, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size, r.font.bold, r.font.name = Pt(size), True, BODY
    r.font.color.rgb = color
    return c


def arrow(slide, x1, y1, x2, y2, color=MUTED):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(2)
    ln = c.line._get_or_add_ln()
    from lxml import etree
    tail = etree.SubElement(ln, "{http://schemas.openxmlformats.org/drawingml/2006/main}tailEnd")
    tail.set("type", "triangle")
    return c


page = [0]


def content_slide(title, notes):
    s = prs.slides.add_slide(BLANK)
    page[0] += 1
    text(s, 0.6, 0.38, 12.1, 0.8, title, size=34, bold=True, font=HEAD, color=INK, name="Title")
    text(s, 0.6, 7.02, 6, 0.3, "Aldilaijan & Thayal  ·  COE-509 Final Project", size=10, color=MUTED)
    text(s, 11.73, 7.02, 1.0, 0.3, str(page[0]), size=10, color=MUTED, align=PP_ALIGN.RIGHT)
    s.notes_slide.notes_text_frame.text = notes
    return s


def style_chart(chart, colors, legend=True, size=12, title=None):
    chart.font.name = BODY
    chart.font.size = Pt(size)
    chart.font.color.rgb = MUTED
    if title:
        chart.has_title = True
        chart.chart_title.text_frame.text = title
        tp = chart.chart_title.text_frame.paragraphs[0]
        tp.runs[0].font.size, tp.runs[0].font.bold = Pt(14), True
        tp.runs[0].font.color.rgb = INK
        tp.runs[0].font.name = BODY
    else:
        chart.has_title = False
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(size)
    for s, c in zip(chart.plots[0].series, colors):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = c
    va = chart.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = LINE
    va.format.line.fill.background()
    va.tick_labels.font.size = Pt(size)
    ca = chart.category_axis
    ca.format.line.color.rgb = LINE
    ca.tick_labels.font.size = Pt(size)


# 1 ─ Title ───────────────────────────────────────────────────────────────────────────
s = prs.slides.add_slide(BLANK)
page[0] += 1
s.background.fill.solid()
s.background.fill.fore_color.rgb = NAVY
text(s, 0.7, 1.35, 7.4, 2.6,
     "CPU, GPU, or Both?\nLossless File Compression with an OpenCL ZIP Encoder",
     size=38, bold=True, font=HEAD, color=WHITE, name="Title")
text(s, 0.7, 4.15, 7.2, 0.9,
     "An end-to-end performance characterization of oclzip on three Windows systems, "
     "4 real-world collections and 15 SDRBench datasets",
     size=17, color=SOFT)
text(s, 0.7, 5.55, 7.2, 1.1, [
    [("Abdullah Aldilaijan  ·  Muhammed Sajith Thayal", {"bold": True, "color": WHITE})],
    "COE-509: Special Topics in CA and HPC  ·  KFUPM  ·  9 December 2026"], size=15, color=SOFT, space_after=4)
# Motif: a slice of the Ryzen winning-mode map (blue = CPU, magenta = CPU+GPU, green = GPU).
ROWS = ["CCHCCCCCCCC", "HCCCCCCCCCC", "CCHCHCHCCHC", "HCHHCCCCCHC", "HGCCCHHCHCC",
        "HCCHCHHCHCC", "CHHCCCHHGCH", "GCCHHHHCCCC", "HCCCHHCCHGG"]
COL = {"C": CPU, "H": HYB, "G": GPU}
for i, row in enumerate(ROWS):
    for j, ch in enumerate(row):
        box(s, 8.75 + j * 0.37, 1.35 + i * 0.37, 0.33, 0.33, COL[ch], shape=MSO_SHAPE.RECTANGLE)
text(s, 8.75, 4.8, 4.0, 0.6, "Fastest mode per dataset and chunk size, Ryzen 9 / RTX 5090",
     size=11, color=SOFT, italic=True)
s.notes_slide.notes_text_frame.text = (
    "Good evening. Our project asks a simple question: when you compress files, does a GPU actually make it faster "
    "end to end? We built our own OpenCL ZIP encoder, oclzip, and measured CPU-only, GPU-only and combined execution "
    "on three very different Windows machines.")

# 2 ─ Problem ─────────────────────────────────────────────────────────────────────────
s = content_slide("A fast kernel is not a fast compressor",
    "GPUs have thousands of cores, so it is tempting to assume GPU compression must be faster. But a real compressor "
    "is a whole application: it starts the OpenCL runtime, schedules chunks, copies data to and from the GPU, and "
    "reads and writes gigabytes from disk. Prior work such as Hybrid-Smash found that the best device depends on "
    "input size and setup overhead. Most GPU compression work times the kernel on data already in GPU memory, "
    "or picks one device per job. We measure the whole job, from the source files on disk to the finished ZIP.")
text(s, 0.6, 1.5, 5.6, 1.9, [
    "DEFLATE is partly sequential, so GPU parallelism comes only from compressing many independent chunks at once.",
    [("Prior work ", {"bold": True}),
     ("mostly times GPU kernels on data already in GPU memory, or picks one device per job (Hybrid-Smash). ", {}),
     ("We time the whole job: disk → ZIP.", {"bold": True, "color": HYB})]], size=16, color=INK, space_after=10)
box(s, 0.6, 3.55, 5.6, 2.9, TINT)
text(s, 0.95, 3.85, 5.0, 0.4, "RESEARCH QUESTION", size=12, bold=True, color=HYB)
text(s, 0.95, 4.3, 5.0, 2.0,
     "Does GPU-only or combined CPU+GPU execution improve end-to-end ZIP throughput on real workloads, "
     "compared with a multicore CPU?", size=21, font=HEAD, color=INK)
costs = [("1", "Runtime start-up", "OpenCL initialization and GPU set-up: a fixed cost per run"),
         ("2", "Data movement", "Copying chunks to the GPU and compressed bytes back"),
         ("3", "Scheduling & ordering", "Chunks finish out of order but must be written in order"),
         ("4", "Storage I/O", "Reading tens of GB and writing the archive to disk")]
text(s, 6.9, 1.5, 5.8, 0.4, "What the measurement includes besides the kernel", size=14, bold=True, color=MUTED)
for k, (n, h, d) in enumerate(costs):
    y = 2.1 + k * 1.12
    badge(s, 6.9, y, 0.62, [CPU, HYB, GPU, AMBER][k], n, size=18)
    text(s, 7.75, y - 0.02, 5.0, 0.4, h, size=18, bold=True)
    text(s, 7.75, y + 0.38, 5.0, 0.5, d, size=14, color=MUTED)

# 3 ─ Implementation ──────────────────────────────────────────────────────────────────
s = content_slide("oclzip: one encoder, three execution modes",
    "oclzip compresses a folder into a standard ZIP64 archive. Each file is cut into fixed chunks, 1 KiB to 1 MiB, "
    "and each chunk becomes an independent DEFLATE stream with fixed Huffman codes. On the GPU, one OpenCL work-item "
    "encodes one chunk. On the CPU we run a C++ port of the same kernel on a thread pool, so all modes produce "
    "byte-identical archives. In combined mode, both devices pull batches from a shared queue, so the faster device "
    "takes more work, and the writer restores the order. The chunking idea is the same as pigz's independent "
    "blocks on Linux; our focus is measuring how CPU, GPU and both perform end to end.")
stages = [("8 read threads", "read + CRC-32\nahead of encoder", MUTED),
          ("Shared batch queue", "numbered batches: 8,192\nchunks (GPU), 512 (both)", INK),
          (None, None, None),
          ("In-order assembler", "restores batch order,\nwrites ZIP headers", INK),
          ("Unbuffered I/O writer", "8 MiB blocks,\npre-sized archive", MUTED)]
xs = [0.6, 3.05, 5.5, 7.95, 10.4]
for x, (h, d, c) in zip(xs, stages):
    if h is None:
        continue
    box(s, x, 1.75, 2.3, 1.55, TINT)
    text(s, x + 0.2, 1.9, 1.9, 0.45, h, size=15, bold=True, color=c, align=PP_ALIGN.CENTER)
    text(s, x + 0.2, 2.42, 1.9, 0.8, d, size=12, color=MUTED, align=PP_ALIGN.CENTER)
box(s, 5.5, 1.5, 2.3, 0.95, CPU)
text(s, 5.6, 1.58, 2.1, 0.8, [[("CPU encoder", {"bold": True, "size": 14})], "C++ port, thread pool"],
     size=12, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
box(s, 5.5, 2.6, 2.3, 0.95, GPU)
text(s, 5.6, 2.68, 2.1, 0.8, [[("GPU encoder", {"bold": True, "size": 14})], "OpenCL, 1 work-item/chunk"],
     size=12, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
for x in (2.9, 5.35, 7.8, 10.25):
    arrow(s, x, 2.52, x + 0.15 if False else x + 0.15, 2.52)
facts = [(CPU, "Byte-identical output", "CPU, GPU and combined modes write the same archive: same algorithm, deterministic scheduler."),
         (HYB, "Dynamic CPU+GPU scheduling", "Each device takes the next batch when idle; the faster device automatically does more of the work."),
         (GPU, "Chunked fixed-Huffman DEFLATE", "Independent chunks, the same idea as pigz's independent blocks, give the GPU parallelism; matches never cross a chunk edge.")]
for k, (c, h, d) in enumerate(facts):
    x = 0.6 + k * 4.1
    box(s, x, 4.15, 3.85, 2.1, WHITE, line=LINE)
    badge(s, x + 0.3, 4.45, 0.5, c, "✓", size=16)
    text(s, x + 0.95, 4.5, 2.75, 0.45, h, size=16, bold=True)
    text(s, x + 0.3, 5.15, 3.3, 1.35, d, size=14, color=MUTED)

# 3b ─ Why chunks: Explorer ZIP vs oclzip ─────────────────────────────────────────────
s = content_slide("Why chunks? Windows Explorer ZIP vs oclzip",
    "For comparison, Windows Explorer's built-in zipper compresses each file as one continuous DEFLATE stream. "
    "DEFLATE does split the stream into blocks, but the 32 KiB match window slides across them, so the whole file "
    "must be compressed in order, on one core. It uses dynamic Huffman tables, so its archives are smaller, but it "
    "runs at only 14 to 62 megabytes per second. oclzip deliberately breaks that dependency: every chunk is an "
    "independent stream, so thousands of chunks can be compressed at once on the GPU or on all CPU cores. We give up "
    "some compression, for example 46 versus 55 percent saved on Miranda, in exchange for 45 to 55 times the speed.")
# Diagram: one sequential stream vs independent chunks.
text(s, 0.6, 1.5, 5.8, 0.4, "Windows Explorer ZIP", size=16, bold=True, color=MUTED)
box(s, 0.6, 1.98, 5.8, 0.6, SOFT, radius=0.15)
text(s, 0.6, 1.98, 5.8, 0.6, "one DEFLATE stream per file", size=14, color=INK, align=PP_ALIGN.CENTER,
     anchor=MSO_ANCHOR.MIDDLE)
arrow(s, 0.7, 2.85, 6.3, 2.85, color=MUTED)
text(s, 0.6, 2.98, 5.8, 0.4, "32 KiB match window slides across the whole file → in order, on 1 core",
     size=13, color=MUTED, italic=True)
text(s, 0.6, 3.75, 5.8, 0.4, "oclzip", size=16, bold=True, color=INK)
for j in range(8):
    x = 0.6 + j * 0.73
    box(s, x, 4.23, 0.65, 0.6, CPU if j % 2 == 0 else GPU, radius=0.15)
    arrow(s, x + 0.325, 4.88, x + 0.325, 5.2, color=MUTED)
text(s, 0.6, 5.28, 5.8, 0.4, "independent chunks → all compressed at once (GPU work-items / CPU threads)",
     size=13, color=MUTED, italic=True)
# Comparison table.
rows = [("", "Explorer ZIP", "oclzip"),
        ("Unit", "Whole file", "1 KiB – 1 MiB chunk"),
        ("Matches", "Across the whole file", "Stop at chunk edge"),
        ("Huffman codes", "Dynamic", "Fixed"),
        ("Parallelism", "1 CPU core", "All cores + GPU"),
        ("Speed", "14–62 MB/s", "up to ~4,200 MB/s"),
        ("Saved on Miranda", "54.7%", "46.3%")]
tbl = s.shapes.add_table(len(rows), 3, Inches(6.9), Inches(1.5), Inches(5.8), Inches(0.5 * len(rows))).table
tbl.columns[0].width, tbl.columns[1].width, tbl.columns[2].width = Inches(1.8), Inches(2.0), Inches(2.0)
for i, row in enumerate(rows):
    tbl.rows[i].height = Inches(0.5)
    for j, val in enumerate(row):
        cell = tbl.cell(i, j)
        cell.fill.solid()
        cell.fill.fore_color.rgb = (NAVY if i == 0 else (TINT if i % 2 else WHITE))
        cell.margin_left = cell.margin_right = Inches(0.12)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cell.text_frame
        tf.text = val
        r = tf.paragraphs[0].runs[0] if val else None
        if r:
            r.font.name, r.font.size = BODY, Pt(14)
            r.font.bold = (i == 0 or j == 0)
            r.font.color.rgb = WHITE if i == 0 else (MUTED if j == 1 else INK)
box(s, 0.6, 5.9, 12.1, 0.85, TINT)
text(s, 0.85, 5.9, 11.6, 0.85, [[("Trade-off: ", {"bold": True, "color": INK}),
     ("chunks cost some compression but unlock parallelism: ", {}),
     ("45–55× faster", {"bold": True, "color": HYB}), (" than Explorer (SDRBench median).", {})]],
     size=15, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# 4 ─ Methodology ─────────────────────────────────────────────────────────────────────
s = content_slide("Setup: 3 systems, 19 workloads, 1,881 runs",
    "We tested three Windows systems: an i7 desktop with an RTX 2070 SUPER and 32 GB of RAM, an i9 laptop with an "
    "RTX 5060 and 32 GB, and a Ryzen 9 9950X3D desktop with an RTX 5090 and 64 GB, all with NVMe SSDs. "
    "The workloads are four real-world folders of applications and games, about 197 GB, and all 15 SDRBench "
    "scientific datasets, 552 GB. Every workload ran in all three modes at 11 chunk sizes, one run per cell. "
    "Throughput is input size divided by the total wall-clock time of the command.")
PLAT = [("i7", "i7 desktop", "Windows 11 Enterprise", RGBColor(0xE0, 0x7B, 0x39),
         [("CPU", [("Core i7-10700K", {}), ("  8C/16T", {"color": MUTED})]),
          ("GPU", [("RTX 2070 SUPER", {})]),
          ("RAM", [("32 GB", {})]),
          ("DISK", [("Crucial P1 2 TB NVMe SSD", {})])]),
        ("i9", "i9 laptop", "Windows 11 Home", RGBColor(0x7B, 0x4F, 0xA0),
         [("CPU", [("Core i9-13900H", {}), ("  14C/20T", {"color": MUTED})]),
          ("GPU", [("RTX 5060 Laptop", {}), ("  8 GB", {"color": MUTED})]),
          ("RAM", [("32 GB", {})]),
          ("DISK", [("Kingston 1 TB NVMe SSD", {})])]),
        ("R9", "Ryzen desktop", "Windows 11 Pro", RGBColor(0x1F, 0x8A, 0x8A),
         [("CPU", [("Ryzen 9 9950X3D", {}), ("  16C/32T", {"color": MUTED})]),
          ("GPU", [("RTX 5090", {})]),
          ("RAM", [("64 GB", {})]),
          ("DISK", [("Crucial T700 NVMe SSD", {})])])]
for k, (tag, name, os_, col, specs) in enumerate(PLAT):
    x, y = 0.6 + k * 4.12, 1.35
    box(s, x, y, 3.88, 3.5, WHITE, line=LINE, radius=0.05, name=f"{name} card")
    badge(s, x + 0.3, y + 0.3, 0.66, col, tag, size=16)
    text(s, x + 1.12, y + 0.3, 2.6, 0.38, name, size=19, bold=True, color=INK)
    text(s, x + 1.12, y + 0.7, 2.6, 0.3, os_, size=12, color=MUTED)
    for r, (lab, runs) in enumerate(specs):
        ry = y + 1.32 + r * 0.53
        text(s, x + 0.3, ry, 0.75, 0.42, lab, size=11, bold=True, color=col, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 1.05, ry, 2.7, 0.42, [runs], size=15, color=INK, anchor=MSO_ANCHOR.MIDDLE)
# Workload / run-matrix band.
box(s, 0.6, 5.12, 12.12, 1.38, TINT, radius=0.06)
STATS = [("19", "workloads: 4 real-world collections\n+ 15 SDRBench datasets", CPU),
         ("749 GB", "of input: 197 GB mixed files\n+ 552 GB scientific data", HYB),
         ("3 × 11", "execution modes × chunk sizes\n(1 KiB to 1 MiB)", GPU),
         ("1,881", "oclzip runs\n(+ 57 Windows Explorer ZIP runs)", INK)]
for k, (big_, lab, c) in enumerate(STATS):
    x = 0.9 + k * 3.0
    text(s, x, 5.22, 2.75, 0.62, big_, size=30, bold=True, font=HEAD, color=c, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x, 5.84, 2.65, 0.6, lab, size=12, color=MUTED)
text(s, 0.6, 6.62, 12.1, 0.3, "Throughput = input bytes ÷ wall-clock time of the whole command "
     "(start-up, reading, compression and writing).", size=12, italic=True, color=MUTED)

# 4b ─ Workloads: real-world collections + SDRBench ──────────────────────────────────────
s = content_slide("Workloads: everyday files and scientific data",
    "We used two families of workloads. First, four real-world collections of mixed files, from 5 to 103 GiB, "
    "about 197 GB and 52,729 files in total. Second, SDRBench, a "
    "public benchmark of real scientific simulation data, used to evaluate data compressors. It has 15 datasets from "
    "climate, cosmology, turbulence, combustion, chemistry, fusion and more, 552 GB in total, mostly raw "
    "floating-point arrays. Those floats barely compress with ZIP, which matters for the results.")
# Left: the four real-world collections.
text(s, 0.6, 1.4, 5.6, 0.4, [[("Real-world collections", {"bold": True, "color": INK}),
                              ("   197 GB · 52,729 files", {"color": MUTED, "size": 14})]], size=18)
COLLS = [("5.2 GiB", "Collection 1", "25,273 files"),
         ("15.3 GiB", "Collection 2", "19,293 files"),
         ("59.5 GiB", "Collection 3", "114 files"),
         ("103.2 GiB", "Collection 4", "8,049 files")]
for k, (size_, name, desc) in enumerate(COLLS):
    y = 1.95 + k * 1.2
    box(s, 0.6, y, 5.6, 1.05, TINT)
    text(s, 0.85, y, 1.9, 1.05, size_, size=22, bold=True, font=HEAD, color=CPU, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 2.8, y + 0.17, 3.3, 0.35, name, size=15, bold=True, color=INK)
    text(s, 2.8, y + 0.53, 3.3, 0.4, desc, size=13, color=MUTED)
# Right: SDRBench, explained in a few words, with every dataset's size.
text(s, 6.75, 1.4, 6.0, 0.4, [[("SDRBench", {"bold": True, "color": INK}),
                               ("   15 datasets · 552 GB", {"color": MUTED, "size": 14})]], size=18)
text(s, 6.75, 1.82, 6.0, 0.4, "Public benchmark of real scientific simulation data", size=15, italic=True, color=HYB)
SDRS = [("QMCPACK", "quantum chemistry", 0.6), ("Brown-Samples", "synthetic", 0.8), ("XGC", "fusion", 3.1),
        ("EXAALT", "molecular dynamics", 4.4), ("NSTX-GPI", "fusion imaging", 4.4), ("NYX", "cosmology", 6.4),
        ("EXAFEL", "X-ray imaging", 10.4), ("SCALE-LETKF", "weather", 13.5), ("NWChem", "chemistry", 19.4),
        ("CESM-ATM", "climate", 26.3), ("Basilisk", "turbulence", 46.2), ("S3D", "combustion", 55.0),
        ("Hurricane-ISABEL", "weather", 93.2), ("Miranda", "turbulence", 118.1), ("HACC", "cosmology", 150.2)]
cd = CategoryChartData()
cd.categories = [f"{n} · {d}" for n, d, _ in SDRS]
cd.add_series("GB", [g for _, _, g in SDRS])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(6.6), Inches(2.25), Inches(6.15), Inches(4.65), cd)
gf.name = "SDRBench dataset sizes chart"
ch = gf.chart
style_chart(ch, [HYB], legend=False, size=11)
ch.plots[0].gap_width = 45
ch.plots[0].has_data_labels = True
dl = ch.plots[0].data_labels
dl.number_format, dl.number_format_is_linked = '0.0" GB"', False
dl.position = XL_LABEL_POSITION.OUTSIDE_END
dl.font.size = Pt(10)
dl.font.color.rgb = INK
ch.value_axis.visible = False
ch.value_axis.has_major_gridlines = False
ch.value_axis.maximum_scale = 185
ch.category_axis.tick_labels.font.size = Pt(11)
ch.category_axis.tick_labels.font.color.rgb = INK

# 5 ─ SDRBench wins ───────────────────────────────────────────────────────────────────
s = content_slide("The CPU wins most cells; GPU-only rarely does",
    "For each of the 165 dataset and chunk-size cells per machine, we asked which mode was fastest. Across all three "
    "machines the CPU won 306 of 495 cells, combined execution 160, and GPU-only just 29. Even the RTX 5090 wins only "
    "10 cells. When the GPU runs alone it is usually the bottleneck; CPU and combined runs mostly wait on writing the "
    "archive. And all modes are 45 to 55 times faster than Windows Explorer's built-in ZIP.")
cd = CategoryChartData()
cd.categories = ["i7 / RTX 2070S", "i9 / RTX 5060L", "Ryzen 9 / RTX 5090"]
cd.add_series("CPU-only", (123, 91, 92))
cd.add_series("CPU+GPU", (42, 55, 63))
cd.add_series("GPU-only", (0, 19, 10))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(0.6), Inches(1.4), Inches(7.0), Inches(5.4), cd)
gf.name = "SDRBench wins chart"
ch = gf.chart
style_chart(ch, [CPU, HYB, GPU], title="Winning mode, SDRBench cells per platform (of 165)")
ch.plots[0].gap_width = 70
ch.plots[0].has_data_labels = True
dl = ch.plots[0].data_labels
dl.number_format, dl.number_format_is_linked = '0;;;', False
dl.position = XL_LABEL_POSITION.CENTER
dl.font.size, dl.font.bold = Pt(13), True
dl.font.color.rgb = WHITE
ch.value_axis.maximum_scale = 165
ch.value_axis.major_unit = 55
big = [("306", "of 495 cells", "CPU-only (62%)", CPU),
       ("160", "of 495 cells", "CPU+GPU (32%)", HYB),
       ("29", "of 495 cells", "GPU-only (6%)", GPU)]
for k, (n, sub, lab, c) in enumerate(big):
    y = 1.5 + k * 1.3
    text(s, 8.1, y, 1.9, 1.0, n, size=48, bold=True, font=HEAD, color=c)
    text(s, 10.1, y + 0.2, 2.6, 0.4, lab, size=16, bold=True)
    text(s, 10.1, y + 0.58, 2.6, 0.4, sub, size=13, color=MUTED)
box(s, 8.1, 5.5, 4.6, 1.25, TINT)
text(s, 8.35, 5.65, 4.1, 1.0, [[("45–55×", {"bold": True, "color": HYB, "size": 20}),
                                ("  median speed-up over Windows Explorer ZIP on SDRBench", {})]],
     size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)

# 6 ─ Winning-mode map: every workload × chunk size (paper Fig. 2) ─────────────────────
import json, os
s = content_slide("Fastest mode for every workload and chunk size",
    "This map shows every single measurement. Each square is one workload at one chunk size, coloured by the mode "
    "that was fastest: blue CPU-only, magenta combined, green GPU-only. Rows are sorted by size, SDRBench on top and "
    "the four real-world collections below the line. The dot marks each row's fastest cell, and the two numbers on the "
    "right are that best speed and Windows Explorer's speed. Blue dominates, especially on small workloads; combined "
    "mode wins more on the Ryzen and the i9; green appears mostly on large, drive-bound datasets and big chunks. And "
    "oclzip's best is 6 to 113 times faster than Explorer.")
WM = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "winmap_data.json")))
MCOL = {"CPU": CPU, "HYB": HYB, "GPU": GPU}
LBL = {"Basilisk-Turbulence": "Basilisk-Turb.", "Hurricane-ISABEL": "Hurricane-ISABEL"}
X0, Y0 = 2.05, 1.62          # left edge of the first panel, top of the first row
CP, CW = 0.212, 0.19         # cell pitch / width
RP, RH = 0.232, 0.205        # row pitch / height
PANEL = 3.62                 # panel pitch
GAP = 0.14                   # extra gap before the collections
NUMW = 0.98                  # width of the two number columns
ns = 15


def row_y(i):
    return Y0 + i * RP + (GAP if i >= ns else 0)


for i, r in enumerate(WM["rows"]):
    text(s, 0.45, row_y(i) - 0.02, X0 - 0.55, RH + 0.04, f"{LBL.get(r['label'], r['label'])} ({r['gb']})", size=10,
         color=INK, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.45, Y0 - 0.33, X0 - 0.55, 0.28, "Workload (GB)", size=10, bold=True, color=INK, align=PP_ALIGN.RIGHT)
for p, plat in enumerate(WM["platforms"]):
    x0 = X0 + p * PANEL
    gw = 10 * CP + CW
    text(s, x0, Y0 - 0.36, gw, 0.3, plat["title"], size=12, bold=True, color=INK, align=PP_ALIGN.CENTER)
    text(s, x0 + gw + 0.02, Y0 - 0.36, 0.52, 0.3, "best", size=10, bold=True, color=MUTED, align=PP_ALIGN.RIGHT)
    text(s, x0 + gw + 0.55, Y0 - 0.36, 0.43, 0.3, "Expl.", size=10, bold=True, color=MUTED, align=PP_ALIGN.RIGHT)
    for i, cells in enumerate(plat["cells"]):
        y = row_y(i)
        for j, m in enumerate(cells):
            box(s, x0 + j * CP, y, CW, RH, MCOL[m], shape=MSO_SHAPE.RECTANGLE)
        dx = x0 + plat["best_idx"][i] * CP + CW / 2
        box(s, dx - 0.06, y + RH / 2 - 0.06, 0.12, 0.12, WHITE, shape=MSO_SHAPE.OVAL)
        box(s, dx - 0.04, y + RH / 2 - 0.04, 0.08, 0.08, INK, shape=MSO_SHAPE.OVAL)
        text(s, x0 + gw + 0.02, y - 0.02, 0.52, RH + 0.04, f"{round(plat['best'][i]):,}", size=10, color=INK,
             align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x0 + gw + 0.55, y - 0.02, 0.43, RH + 0.04, f"{round(plat['expl'][i])}", size=10, color=MUTED,
             align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    ybot = row_y(len(WM["rows"]) - 1) + RH + 0.03
    for j, c in enumerate(WM["chunks"]):
        if j % 2 == 0:
            text(s, x0 + j * CP - 0.15, ybot, CW + 0.3, 0.22, "1K" if c == 1024 else str(c), size=10, color=MUTED,
                 align=PP_ALIGN.CENTER)
    text(s, x0, ybot + 0.2, gw, 0.25, "Chunk size (KiB)", size=10, color=MUTED, align=PP_ALIGN.CENTER)
# Separator between SDRBench and the collections.
ysep = row_y(ns) - (GAP + RP - RH) / 2
ln_ = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.5), Inches(ysep),
                             Inches(X0 + 2 * PANEL + 10 * CP + CW + NUMW), Inches(ysep))
ln_.line.color.rgb = LINE
ln_.line.width = Pt(1)
# Legend.
ly = 6.72
for k, (c, lab) in enumerate([(CPU, "CPU-only"), (HYB, "CPU+GPU"), (GPU, "GPU-only")]):
    box(s, 3.3 + k * 1.55, ly + 0.05, 0.2, 0.2, c, shape=MSO_SHAPE.RECTANGLE)
    text(s, 3.57 + k * 1.55, ly, 1.2, 0.3, lab, size=11, color=MUTED)
box(s, 7.98, ly + 0.07, 0.16, 0.16, INK, shape=MSO_SHAPE.OVAL)
text(s, 8.22, ly, 4.5, 0.3, "fastest cell  ·  best = its MB/s  ·  Expl. = Windows Explorer ZIP MB/s", size=11,
     color=MUTED)

# 7 ─ Chunk size ──────────────────────────────────────────────────────────────────────
s = content_slide("Chunk size: the GPU collapses on large chunks",
    "This is Collection 1 on the Ryzen machine. GPU throughput is flat from 4 to 256 KiB, then falls about five times "
    "at 1 MiB, and combined mode follows it down because the writer waits for the GPU's batches. The CPU barely "
    "changes. The reason: each chunk is encoded serially by one work-item, and the batch is capped to a quarter of "
    "GPU memory, so with 1 MiB chunks far fewer work-items run per launch and the GPU is under-occupied. "
    "16 to 64 KiB is the best compromise for all modes.")
chunks = ["1", "2", "4", "8", "16", "32", "64", "128", "256", "512", "1K"]
cd = CategoryChartData()
cd.categories = chunks
cd.add_series("CPU-only", (1750, 2640, 3534, 3813, 3938, 3978, 3912, 3923, 3865, 3706, 3550))
cd.add_series("CPU+GPU", (1986, 2528, 2636, 2768, 2865, 2846, 2739, 2137, 1628, 1425, 825))
cd.add_series("GPU-only", (1176, 1306, 1382, 1476, 1508, 1505, 1473, 1341, 1085, 601, 310))
gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.6), Inches(1.4), Inches(7.4), Inches(5.4), cd)
gf.name = "Chunk size chart"
ch = gf.chart
style_chart(ch, [CPU, HYB, GPU], title="Collection 1 on Ryzen 9 / RTX 5090 (MB/s vs chunk size, KiB)")
for ser, c in zip(ch.plots[0].series, [CPU, HYB, GPU]):
    ser.format.line.color.rgb = c
    ser.format.line.width = Pt(2.75)
    ser.smooth = False
    ser.marker.style = XL_MARKER_STYLE.CIRCLE
    ser.marker.size = 7
    ser.marker.format.fill.solid()
    ser.marker.format.fill.fore_color.rgb = c
    ser.marker.format.line.color.rgb = c
ch.value_axis.tick_labels.number_format = '#,##0'
ch.value_axis.tick_labels.number_format_is_linked = False
text(s, 8.5, 1.5, 4.2, 0.4, "GPU-only, 16 KiB → 1 MiB", size=14, bold=True, color=MUTED)
drops = [("RTX 5090", "1,508 → 310"), ("RTX 2070 SUPER", "734 → 239"), ("RTX 5060 Laptop", "630 → 212")]
for k, (g, v) in enumerate(drops):
    y = 1.95 + k * 0.5
    text(s, 8.5, y, 2.2, 0.4, g, size=14)
    text(s, 10.6, y, 2.1, 0.4, v + " MB/s", size=14, bold=True, color=GPU, align=PP_ALIGN.RIGHT)
box(s, 8.5, 3.6, 4.2, 1.6, TINT)
text(s, 8.75, 3.75, 3.75, 1.35, [[("Why: ", {"bold": True, "color": INK}),
     ("one work-item encodes one chunk serially, and a batch is capped at ¼ of GPU memory, "
      "so 1 MiB chunks give far fewer work-items per launch than the 8,192 used for small chunks.", {})]],
     size=14, color=MUTED)
text(s, 8.5, 5.55, 4.2, 0.9, [[("Sweet spot: ", {"bold": True}), ("16–64 KiB", {"bold": True, "color": HYB}),
     (" for every mode", {})]], size=17, color=INK)

# 8 ─ Workload size, part 1: best CPU vs GPU throughput per system (paper Fig. 5) ───────
NS = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
LOGX = [-0.201, -0.092, 0.487, 0.647, 0.647, 0.747, 0.809, 1.017, 1.132, 1.215, 1.288, 1.420, 1.664, 1.740,
        1.806, 1.969, 2.045, 2.072, 2.177]
SIZES = [round(10 ** v, 2) for v in LOGX]
PCOL = [RGBColor(0xE0, 0x7B, 0x39), RGBColor(0x7B, 0x4F, 0xA0), RGBColor(0x1F, 0x8A, 0x8A)]
PTITLES = ["i7 / RTX 2070 SUPER", "i9 / RTX 5060 Laptop", "Ryzen 9 / RTX 5090"]


def add_log_trendline(ser, color):
    tl = etree.Element(NS + "trendline")
    sp = etree.SubElement(tl, NS + "spPr")
    ln = etree.SubElement(sp, A + "ln", w="34925")
    fill = etree.SubElement(ln, A + "solidFill")
    etree.SubElement(fill, A + "srgbClr", val=str(color))
    etree.SubElement(tl, NS + "trendlineType", val="log")
    etree.SubElement(tl, NS + "dispRSqr", val="0")
    etree.SubElement(tl, NS + "dispEq", val="0")
    ser._element.find(NS + "xVal").addprevious(tl)


def scatter_panel(slide, x, y, w, h, title, series, ymax, yunit, yfmt):
    """series: list of (name, ys, colour, marker_style). Log-scale x (workload size), log trendline per series."""
    xy = XyChartData()
    for name, ys, _, _ in series:
        sr = xy.add_series(name)
        for sx_, sy_ in zip(SIZES, ys):
            sr.add_data_point(sx_, sy_)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, Inches(x), Inches(y), Inches(w), Inches(h), xy)
    gf.name = f"{title} panel"
    ch = gf.chart
    style_chart(ch, [c for _, _, c, _ in series], legend=False, size=11, title=title)
    for sr, (_, _, c, mk) in zip(ch.plots[0].series, series):
        sr.format.line.fill.background()
        sr.marker.style = mk
        sr.marker.size = 7
        sr.marker.format.fill.solid()
        sr.marker.format.fill.fore_color.rgb = c
        sr.marker.format.line.color.rgb = WHITE
        add_log_trendline(sr, c)
    xa, ya = ch.category_axis, ch.value_axis
    xa.minimum_scale, xa.maximum_scale = 0.5, 200
    xa._element.find(NS + "scaling").insert(0, etree.Element(NS + "logBase", val="10"))
    xa.crosses = XL_AXIS_CROSSES.MINIMUM
    xa.has_major_gridlines = False
    xa.has_title = True
    xa.axis_title.text_frame.text = "Workload size (GB, log scale)"
    ya.minimum_scale, ya.maximum_scale, ya.major_unit = 0, ymax, yunit
    ya.tick_labels.number_format, ya.tick_labels.number_format_is_linked = yfmt, False
    r = xa.axis_title.text_frame.paragraphs[0].runs[0]
    r.font.size, r.font.bold, r.font.name = Pt(11), False, BODY
    r.font.color.rgb = MUTED
    return ch


def legend_row(slide, items, y):
    """items: (colour, label, is_line). Centered row of legend keys above the panels."""
    x = 6.67 - sum(0.45 + 0.09 * len(t) for _, t, _ in items) / 2
    for c, t, is_line in items:
        if is_line:
            l = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x), Inches(y + 0.15), Inches(x + 0.32),
                                           Inches(y + 0.15))
            l.line.color.rgb = c
            l.line.width = Pt(2.75)
        else:
            box(slide, x + 0.08, y + 0.06, 0.18, 0.18, c,
                shape=MSO_SHAPE.ISOSCELES_TRIANGLE if is_line is None else MSO_SHAPE.OVAL)
        text(slide, x + 0.4, y, 0.09 * len(t) + 0.2, 0.3, t, size=12, color=MUTED)
        x += 0.45 + 0.09 * len(t) + 0.15


CPU_BEST = [[1450.7, 1683.5, 1823.9, 1536.4, 2408.6, 1670.3, 1676.3, 1540.7, 1841.4, 1791.5, 937.4, 872.7, 773.7,
             883.1, 1036.7, 882.5, 911.7, 1018.0, 731.2],
            [1576.9, 1235.1, 1252.4, 1119.5, 2046.3, 1538.3, 1696.7, 1960.3, 734.8, 2152.9, 891.3, 336.2, 225.2,
             268.9, 778.6, 415.9, 274.6, 179.7, 507.6],
            [1089.5, 3597.1, 1660.2, 3142.6, 4380.0, 3977.7, 2568.2, 1980.3, 1544.3, 4196.3, 1456.4, 3435.8, 2847.1,
             1222.0, 2061.7, 1561.6, 1313.0, 2127.7, 1281.1]]
GPU_BEST = [[368.3, 442.4, 485.4, 424.8, 774.5, 733.9, 448.2, 437.8, 495.2, 732.4, 451.2, 494.3, 452.1, 463.1, 604.1,
             566.0, 519.1, 649.0, 458.6],
            [267.4, 311.2, 574.5, 481.6, 749.9, 629.7, 635.6, 619.9, 435.6, 613.4, 478.5, 314.5, 183.7, 202.0, 356.3,
             256.7, 166.3, 180.4, 405.1],
            [443.8, 649.7, 692.8, 858.2, 1773.5, 1508.2, 1233.1, 1393.3, 1065.6, 1484.4, 1164.6, 1200.9, 1086.0, 996.7,
             1313.6, 1686.4, 963.3, 1487.6, 1621.0]]
AVG = [("CPU 1,742 → 894", "GPU 534 → 518"), ("CPU 1,531 → 431", "GPU 532 → 283"),
       ("CPU 2,814 → 1,923", "GPU 1,110 → 1,280")]
s = content_slide("Bigger workloads: the CPU slows down, the GPU holds",
    "Each panel is one system. Every dot is the best speed one workload reached, blue for CPU-only and green for "
    "GPU-only, against workload size on a log scale; the lines are trends. On all three systems the blue line falls: "
    "once workloads no longer fit in memory, the CPU becomes limited by storage. The green line stays flat on the i7, "
    "falls less than the CPU on the i9, and only rises on the Ryzen with the RTX 5090. So the gap narrows mainly "
    "because the CPU slows down, not because the GPU speeds up. The numbers under each panel are averages for the 10 "
    "smallest and 9 largest workloads, in MB/s. Size and storage are confounded here, so this is a system effect.")
legend_row(s, [(CPU, "CPU-only (best per workload)", False), (GPU, "GPU-only (best per workload)", None),
               (CPU, "CPU trend", True), (GPU, "GPU trend", True)], 1.25)
for k in range(3):
    x = 0.45 + k * 4.18
    ymax, unit = (5000, 1000) if k == 2 else (3000, 1000)
    scatter_panel(s, x, 1.6, 4.1, 3.95, PTITLES[k],
                  [("CPU-only", CPU_BEST[k], CPU, XL_MARKER_STYLE.CIRCLE),
                   ("GPU-only", GPU_BEST[k], GPU, XL_MARKER_STYLE.TRIANGLE)], ymax, unit, '#,##0')
    text(s, x + 0.4, 5.58, 3.6, 0.32, [[(AVG[k][0], {"color": CPU, "bold": True}), ("   ", {}),
                                        (AVG[k][1], {"color": GPU, "bold": True})]], size=12, align=PP_ALIGN.CENTER)
box(s, 0.6, 6.05, 12.1, 0.75, TINT)
text(s, 0.85, 6.05, 11.6, 0.75, [[("The gap narrows mainly because the CPU becomes storage-bound, ", {"bold": True, "color": INK}),
     ("not because the GPU gets faster (only the RTX 5090 improves). Averages above: 10 smallest → 9 largest, MB/s; "
      "y-axes differ per system.", {})]], size=13, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# 8b ─ Workload size, part 2: GPU share of the work in combined mode (paper Fig. 4b) ────
SHARE = [[16.0, 16.7, 16.4, 16.6, 21.1, 17.8, 16.6, 16.2, 19.6, 21.5, 24.9, 28.1, 27.2, 26.8, 26.5, 25.3, 26.3, 31.3, 32.1],
         [21.3, 25.0, 30.6, 31.7, 27.5, 21.5, 25.0, 21.9, 33.4, 18.1, 29.8, 37.0, 43.3, 41.4, 33.6, 35.3, 42.1, 38.2, 43.9],
         [26.6, 15.4, 28.4, 24.1, 18.5, 14.8, 25.0, 23.2, 31.1, 17.9, 33.2, 28.7, 25.3, 29.7, 23.4, 25.0, 28.2, 28.6, 27.4]]
SHARE_TXT = [("17.9% → 27.6%", "ρ 0.88"), ("25.6% → 38.3%", "ρ 0.77"), ("22.5% → 27.7%", "ρ 0.39")]
s = content_slide("Bigger workloads: the GPU takes more of the work",
    "This is the same trend seen from the scheduler. In combined mode, each device takes the next batch when it is "
    "free, so the share of chunks the GPU compresses shows how well it keeps up. Each panel is one system; each dot "
    "is one workload, and the line is the trend. On the i7 the GPU's share rose from about 18 to 28 percent, on the "
    "i9 from 26 to 38 percent, with rank correlations of 0.88 and 0.77. On the Ryzen it rose less, from 22 to 28 "
    "percent, because its CPU is so fast. Again, large runs are also drive-bound, which slows the CPU and leaves "
    "more batches for the GPU.")
legend_row(s, [(MUTED, "Median GPU share of chunks in combined CPU+GPU runs (one dot per workload)", False),
               (MUTED, "trend", True)], 1.25)
for k in range(3):
    x = 0.45 + k * 4.18
    scatter_panel(s, x, 1.6, 4.1, 3.95, PTITLES[k],
                  [("GPU share", [v / 100 for v in SHARE[k]], PCOL[k], XL_MARKER_STYLE.CIRCLE)], 0.5, 0.1, '0%')
    text(s, x + 0.4, 5.58, 3.6, 0.32, [[(SHARE_TXT[k][0], {"color": PCOL[k], "bold": True}),
                                        ("   " + SHARE_TXT[k][1], {"color": MUTED})]], size=12, align=PP_ALIGN.CENTER)
box(s, 0.6, 6.05, 12.1, 0.75, TINT)
text(s, 0.85, 6.05, 11.6, 0.75, [[("Why: ", {"bold": True, "color": INK}),
     ("each device grabs the next batch when free, so a bigger GPU share means the GPU kept up better, partly because "
      "large, drive-bound runs slow the CPU. Values: 10 smallest → 9 largest workloads.", {})]],
     size=13, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)

# 9 ─ Conclusions ─────────────────────────────────────────────────────────────────────
s = prs.slides.add_slide(BLANK)
page[0] += 1
s.background.fill.solid()
s.background.fill.fore_color.rgb = NAVY
text(s, 0.6, 0.45, 12.1, 0.8, "Takeaways", size=36, bold=True, font=HEAD, color=WHITE, name="Title")
take = [(CPU, "CPU-only is the safe default", "Best in 306 of 495 SDRBench cells and 11 of 12 real-world cases."),
        (HYB, "Combined helps selectively", "Fast GPU + large workload: up to 1.27× the CPU on the RTX 5090 system."),
        (GPU, "GPU-only rarely wins", "Serial per-chunk encoding and fixed start-up cost; collapses at large chunks."),
        (AMBER, "Storage often decides", "Archive writing limited most CPU and combined runs on large workloads.")]
for k, (c, h, d) in enumerate(take):
    x = 0.6 + (k % 2) * 6.15
    y = 1.55 + (k // 2) * 1.75
    box(s, x, y, 5.9, 1.5, RGBColor(0x22, 0x2E, 0x3E))
    badge(s, x + 0.3, y + 0.42, 0.65, c, str(k + 1), size=18, color=NAVY if c == AMBER else WHITE)
    text(s, x + 1.2, y + 0.25, 4.5, 0.45, h, size=18, bold=True, color=WHITE)
    text(s, x + 1.2, y + 0.72, 4.5, 0.7, d, size=14, color=SOFT)
text(s, 0.6, 5.1, 7.7, 1.9, [
    [("Contributions  ", {"bold": True, "color": WHITE}),
     ("a disk-to-archive characterization of CPU, GPU and combined ZIP compression on 3 systems and 749 GB; "
      "evidence that storage, not compute, often sets the speed; oclzip, open source, with byte-identical "
      "output in every mode (627/627 verified).", {})],
    [("Advice  ", {"bold": True, "color": WHITE}),
     ("default to the CPU · 16–64 KiB chunks · separate source and archive drives.", {})],
    [("Limits  ", {"bold": True, "color": WHITE}),
     ("single runs per cell; platforms not controlled; fixed Huffman only.", {})]],
    size=14, color=SOFT, space_after=6)
text(s, 8.7, 5.3, 4.0, 1.0, "Questions?", size=40, bold=True, font=HEAD, color=AMBER, align=PP_ALIGN.RIGHT)
text(s, 8.2, 6.3, 4.5, 0.5, "github.com/abdullah-aldilaijan/OpenCL_File_Compression", size=11, color=SOFT,
     align=PP_ALIGN.RIGHT)
s.notes_slide.notes_text_frame.text = (
    "To summarize: GPU offloading is not automatically faster for file compression when you measure the whole "
    "application. The CPU was the most consistent choice. Combined execution helped where the GPU was fast and the "
    "workload large. GPU-only rarely won. And storage often decided the result more than compute. All 627 archive "
    "groups were byte-identical across modes. Our main contribution is this end-to-end measurement and the "
    "insight that storage often sets the speed; practically, default to the CPU, use 16 to 64 KiB chunks, and put "
    "the archive on a separate drive. The main limits are single runs and uncontrolled platforms. "
    "Thank you, we are happy to take questions.")

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
