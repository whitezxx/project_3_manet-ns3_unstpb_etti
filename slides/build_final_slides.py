#!/usr/bin/env python3
"""
build_final_slides.py -- final presentation of Project 3, in the style of slides/midterm.pptx.

Usage:  python build_final_slides.py <midterm.pptx> <figures_dir> <out.pptx>
        (requires python-pptx; figures_dir = the PNGs listed in slides/README.md)

The midterm deck is used as the template (theme, Blank layout, 16:9); its slides are removed
and the final slides are drawn with the same elements: 28 pt blue title + rule, blue header
tables with alternating rows, light-blue boxes, blue footer with page numbers.
Every number on the slides comes from plots/*/ (kpis_summary.csv, energy_summary.csv,
burst_vs_cbr.csv) or NOTES.md; the figures are the PNGs written by the analysis scripts.
"""
import copy
import os
import re
import sys

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

BLUE = RGBColor(0x00, 0x48, 0x84)
DARK = RGBColor(0x22, 0x22, 0x22)
GREY = RGBColor(0x44, 0x44, 0x44)
LIGHT = RGBColor(0x78, 0x78, 0x78)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BOXFILL = RGBColor(0xE8, 0xEE, 0xF6)
ZEBRA = RGBColor(0xF0, 0xF2, 0xF6)
CODEFILL = RGBColor(0xF5, 0xF6, 0xF8)
CODELINE = RGBColor(0xD0, 0xD4, 0xDC)
GREEN = RGBColor(0x1E, 0x7B, 0x34)
FOOTER = "Project 3 – MANET routing in ns-3"

MID, FIGS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
prs = Presentation(MID)

# ------------------------------------------------------------------ remove the midterm slides
sldIdLst = prs.slides._sldIdLst
for sldId in list(sldIdLst):
    prs.part.drop_rel(sldId.rId)
    sldIdLst.remove(sldId)
BLANK = prs.slide_layouts[0]

slides = []  # (slide, notes)


# ------------------------------------------------------------------ helpers
RUN_RE = re.compile(r"(\*\*.+?\*\*|`.+?`)")


def add_runs(par, text, size, color=DARK, bold=False, mono_size=None):
    """Mini markup: **bold**, `monospace`."""
    for part in RUN_RE.split(text):
        if not part:
            continue
        r = par.add_run()
        b = bold
        mono = False
        if part.startswith("**") and part.endswith("**"):
            part, b = part[2:-2], True
        elif part.startswith("`") and part.endswith("`"):
            part, mono = part[1:-1], True
        r.text = part
        r.font.size = Pt(mono_size if (mono and mono_size) else size)
        r.font.bold = b
        r.font.color.rgb = color
        if mono:
            r.font.name = "Consolas"


def set_bullet(par, char="•", marL=285750, indent=-285750):
    pPr = par._p.get_or_add_pPr()
    pPr.set("marL", str(marL))
    pPr.set("indent", str(indent))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    bu = etree.SubElement(pPr, qn("a:buChar"))
    bu.set("char", char)


def no_bullet(par):
    pPr = par._p.get_or_add_pPr()
    pPr.set("marL", "0")
    pPr.set("indent", "0")


def textbox(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, margin=73152):
    """paras: list of (kind, text) with kind in
       'h'  heading 20 pt bold blue          'b'  bullet 17 pt
       'bs' bullet 16 pt                     'p'  plain 17 pt
       't'  plain 16 pt grey centred         ('raw', text, size, color, bold, align, bullet, space_before)"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Emu(margin)
    first = True
    for item in paras:
        par = tf.paragraphs[0] if first else tf.add_paragraph()
        kind = item[0]
        if kind == "h":
            no_bullet(par)
            if not first:
                par.space_before = Emu(203200)
            add_runs(par, item[1], 20, BLUE, True)
        elif kind in ("b", "bs", "bx"):
            set_bullet(par)
            par.space_before = Emu(76200 if kind != "bx" else 127000)
            add_runs(par, item[1], {"b": 17, "bs": 16, "bx": 18}[kind], DARK, False,
                     mono_size={"b": 16, "bs": 15, "bx": 17}[kind])
        elif kind == "p":
            no_bullet(par)
            if not first:
                par.space_before = Emu(76200)
            add_runs(par, item[1], 17, DARK)
        elif kind == "raw":
            _, text, size, color, bold, align, bullet, sb = item
            if bullet:
                set_bullet(par)
            else:
                no_bullet(par)
            if sb:
                par.space_before = Emu(sb)
            par.alignment = align
            add_runs(par, text, size, color, bold)
        first = False
    return tb


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Emu(9525)
    s.shadow.inherit = False
    tf = s.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    return s


def box(slide, x, y, w, h, lines, size=15, fill=BOXFILL, bold_first=True):
    s = rect(slide, x, y, w, h, fill)
    tf = s.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Emu(64008)
    for i, ln in enumerate(lines):
        par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        par.alignment = PP_ALIGN.CENTER
        add_runs(par, ln, size if i == 0 else size - 2, DARK, bold=(i == 0 and bold_first),
                 mono_size=(size if i == 0 else size - 2) - 1)
    return s


def arrow(slide, x1, y1, x2, y2, color=BLUE):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(2.25)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def table(slide, x, y, col_w, rows, size=15, row_h=0.42, align=None, bold_col0=False,
          highlight=None):
    """rows[0] = header. align: list of PP_ALIGN per column. highlight: {(r, c): RGBColor} text colour."""
    nr, nc = len(rows), len(rows[0])
    gf = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(sum(col_w)), Inches(row_h * nr))
    t = gf.table
    # plain style like the midterm: no banding from the table style, our own fills
    tblPr = t._tbl.tblPr
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")
    for j, w in enumerate(col_w):
        t.columns[j].width = Inches(w)
    for i in range(nr):
        t.rows[i].height = Inches(row_h)
        for j in range(nc):
            c = t.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = BLUE if i == 0 else (WHITE if i % 2 == 1 else ZEBRA)
            c.margin_left = c.margin_right = Emu(64008)
            c.margin_top = c.margin_bottom = Emu(27432)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.word_wrap = True
            par = tf.paragraphs[0]
            par.alignment = (align[j] if align else PP_ALIGN.LEFT)
            col = WHITE if i == 0 else (highlight.get((i, j), DARK) if highlight else DARK)
            add_runs(par, str(rows[i][j]), size, col, bold=(i == 0 or (bold_col0 and j == 0)),
                     mono_size=size - 1)
    return gf


def picture(slide, name, x, y, w=None, h=None):
    path = os.path.join(FIGS, name)
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(path, Inches(x), Inches(y), **kw)


def code_box(slide, x, y, w, h, lines, size=15):
    s = rect(slide, x, y, w, h, CODEFILL, line=CODELINE)
    tf = s.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Emu(137160)
    for i, ln in enumerate(lines):
        par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        par.alignment = PP_ALIGN.LEFT
        r = par.add_run()
        r.text = ln
        r.font.name = "Consolas"
        r.font.size = Pt(size)
        r.font.color.rgb = LIGHT if ln.startswith("#") else DARK
    return s


def new_slide(title, notes=""):
    s = prs.slides.add_slide(BLANK)
    if title:
        tb = s.shapes.add_textbox(Inches(0.5), Inches(0.28), Inches(12.3), Inches(0.75))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.BOTTOM
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Emu(18288)
        add_runs(tf.paragraphs[0], title, 28, BLUE, True)
        rect(s, 0.5, 1.06, 12.33, 0.03, BLUE)
    slides.append((s, notes))
    return s


def finish():
    n = len(slides)
    for i, (s, notes) in enumerate(slides, 1):
        rect(s, 0, 7.10, 13.333, 0.40, BLUE)
        for (x, w, text, al) in [(0.3, 5.0, FOOTER, PP_ALIGN.LEFT),
                                 (10.03, 3.0, f"{i} / {n}", PP_ALIGN.RIGHT)]:
            tb = s.shapes.add_textbox(Inches(x), Inches(7.10), Inches(w), Inches(0.40))
            tf = tb.text_frame
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Emu(45720)
            p = tf.paragraphs[0]
            p.alignment = al
            add_runs(p, text, 11, WHITE)
        if notes:
            s.notes_slide.notes_text_frame.text = notes


L, C, R = PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.RIGHT

# ================================================================== 1. title
s = new_slide(None, "Presenter: Lupu. Introduce the team and who presents what. 15 min talk + live demo.")
rect(s, 0, 0, 13.333, 0.18, BLUE)
textbox(s, 0.8, 1.35, 11.73, 1.0, [("raw", "MANET Routing in ns-3: AODV vs OLSR vs DSDV", 36, BLUE, True, C, False, 0)])
textbox(s, 0.8, 2.35, 11.73, 0.6, [("raw", "Final presentation – Data Communications, Project 3", 20, GREY, False, C, False, 0)])
rect(s, 4.67, 3.10, 4.0, 0.03, BLUE)
table(s, 2.17, 3.5, [3.6, 2.8, 2.6], [
    ["Member", "Part", "Presents"],
    ["Lupu Gabriel-Irinel", "simulation (C++)", "scenario, mobility, energy"],
    ["Filimon Alexandra-Elena", "instrumentation, batch", "matrix, routing load, demo"],
    ["Ermilios Ilias-Alexandros", "analysis, report", "results, bursts, conclusions"],
], size=14)
textbox(s, 0.8, 5.55, 11.73, 0.5, [("raw", "Academic year 2026–2027", 16, LIGHT, False, C, False, 0)])
textbox(s, 0.8, 6.0, 11.73, 0.45, [("raw", "github.com/whitezxx/project_3_manet-ns3_unstpb_etti", 14, LIGHT, False, C, False, 0)])

# ================================================================== 2. objective
s = new_slide("Objective, questions and scenario",
              "Presenter: Lupu. Same scenario as at the midterm (guideline defaults, nothing changed). "
              "Density k = n*pi*r^2/A: 3.1 / 6.3 / 12.6 neighbours. Questions Q1-Q5 structure the results part.")
textbox(s, 0.5, 1.22, 12.3, 0.85, [("raw", "Goal: compare reactive (AODV), proactive link-state (OLSR) and proactive distance-vector "
        "(DSDV) routing on identical topology, traffic and seeds, under varying density and mobility.",
        18, DARK, True, L, False, 0)])
table(s, 0.5, 2.2, [2.4, 5.3], [
    ["Parameter", "Value"],
    ["Area / range", "500 m × 500 m (fixed) / 100 m"],
    ["PHY / MAC", "802.11g ad hoc, fixed 6 Mbps"],
    ["Traffic", "10 CBR/UDP flows, 128 B, 2 pkt/s"],
    ["Offered load", "20 pkt/s = 20.48 kbit/s"],
    ["Duration", "200 s, first 20 s discarded"],
    ["Mobility", "RandomWaypoint, pause 2 s"],
    ["Seeds", "5 per point (RngRun 1–5)"],
], size=15)
b = rect(s, 8.6, 2.2, 4.23, 3.36, BOXFILL)
textbox(s, 8.75, 2.28, 3.95, 3.25, [
    ("h", "Questions"),
    ("bs", "**Q1** density: 25 / 50 / 100 nodes"),
    ("bs", "**Q2** speed: 0 / 1 / 10 m/s"),
    ("bs", "**Q3** topology or protocol?"),
    ("bs", "**Q4** cost: control, delay, energy"),
    ("bs", "**Q5** bursty traffic"),
])
textbox(s, 0.5, 5.75, 12.3, 0.9, [("raw", "Density = neighbours per node  k = n·π·r²/A :   25 nodes → 3.1,   50 → 6.3,   100 → 12.6",
                                    17, GREY, False, C, False, 0)])

# ================================================================== 3. pipeline
s = new_slide("What we built: one command from simulation to report",
              "Presenter: Filimon. White boxes = our code. run_matrix.sh calls the binary directly with xargs -P 22; "
              "a run counts only when its .done marker exists, so an interrupted batch resumes. "
              "reproduce_all.sh = 3 batches (225 runs) + every figure and table; FROM_LOGS=1 re-does only the analysis.")
textbox(s, 0.5, 1.30, 12.33, 0.45, [("raw", "`reproduce_all.sh`:  batch → simulate → log → analyse → figures", 18, BLUE, True, C, False, 0)])
xs = [0.5, 3.03, 5.56, 8.09, 10.62]
labels = [["run_matrix.sh", "75 runs per batch", "22 in parallel", "resumable (.done)"],
          ["manet-compare.cc", "ns-3.48 scenario", "CBR / burst sender", "fixed RNG streams"],
          ["Per-packet CSV", "_tx _rx _ctrl _hops", "_pos _energy", "_summary"],
          ["analyze_*.py", "warm-up, KPIs", "BFS connectivity", "mean ± 95 % CI"],
          ["Outputs", "figures (PNG/PDF)", "LaTeX tables", "report + slides"]]
for x, lab in zip(xs, labels):
    box(s, x, 2.0, 2.2, 2.2, lab, size=15)
for x in xs[:-1]:
    arrow(s, x + 2.22, 3.1, x + 2.51, 3.1)
textbox(s, 0.5, 4.5, 12.33, 0.5, [("raw", "NS3_DIR=~/project_dc/ns-3-dev ./reproduce_all.sh   →  225 runs + all figures in ≈ 6 min",
                                   17, DARK, False, C, False, 0)]).text_frame.paragraphs[0].runs[0].font.name = "Consolas"
textbox(s, 0.5, 5.15, 12.33, 1.6, [
    ("raw", "Core matrix: 75 runs in 154 s (12 cores).  Raw logs versioned: 201 MB → 22 MB (xz) + SHA256SUMS.",
     17, GREY, False, C, False, 0),
    ("raw", "FROM_LOGS=1: every figure and table recomputed from the archived logs in ≈ 20 s – nothing typed by hand.",
     17, GREY, False, C, False, 76200),
])

# ================================================================== 4. measurement rules
s = new_slide("Fair comparison and measurement rules",
              "Presenter: Lupu. CbrSend: OnOff stopped generating while no route existed (OLSR 3431 vs 3954 offered). "
              "Fixed RNG streams => same positions/flows; run_matrix.sh checks the flow tables of the 3 protocols for all 225 runs. "
              "Hop count: every forwarder decrements TTL, so hops = 65 - TTL at the sink. PDR_conn: BFS on the 100 m unit-disk graph.")
textbox(s, 0.5, 1.25, 6.0, 5.7, [
    ("h", "Same conditions for every protocol"),
    ("b", "Custom `CbrSend`: exactly 2 pkt/s per flow, whatever the routing state."),
    ("b", "Fixed RNG streams: same positions, movements and flows; flow tables checked in **225/225** runs."),
    ("h", "Measured on one clock"),
    ("b", "Send time carried in the packet → delay on simulated time."),
    ("b", "Hop count = `65 − TTL` at the sink (not FlowMonitor)."),
    ("b", "Warm-up 20 s by send time; control counted at IPv4 Tx by UDP port."),
    ("h", "Topology vs protocol"),
    ("b", "Positions logged → BFS on the 100 m graph → **PDR over connected packets**."),
])
table(s, 6.85, 1.35, [1.75, 4.2], [
    ["KPI", "Definition"],
    ["PDR (%)", "received / offered data packets"],
    ["PDR_conn (%)", "same, packets that had a path"],
    ["Delay (ms)", "t_rx − t_tx: mean, p50, p95"],
    ["Jitter (ms)", "mean |d_i − d_(i−1)| per flow"],
    ["NRL", "control pkts sent / data pkts delivered"],
    ["Hops", "mean of 65 − TTL at the sink"],
], size=14, row_h=0.45)
box(s, 6.85, 4.75, 5.95, 1.25, ["Statistics: 5 seeds per point", "mean ± t · s / √5,   t(0.975; 4) = 2.776",
                                 "p99 only for runs with ≥ 1000 samples"], size=16)

# ================================================================== 5. matrix
s = new_slide("Core matrix: 75 runs, all completed",
              "Presenter: Filimon. One factor at a time, 50-node static point shared. Run times are per run during the "
              "22-parallel batch (upper bounds). Warm-up: 40 s changes PDR by <= 1.9 pp; only DSDV's mean delay depends on it "
              "(slow convergence, shown later) -> kept 20 s for all.")
table(s, 0.5, 1.35, [1.7, 1.2, 1.3, 1.0, 1.0], [
    ["Sweep", "Nodes", "Speed", "k", "Runs"],
    ["Density", "25", "0 m/s", "3.1", "15"],
    ["Density", "50", "0 m/s", "6.3", "15"],
    ["Density", "100", "0 m/s", "12.6", "15"],
    ["Speed", "50", "1 m/s", "6.3", "15"],
    ["Speed", "50", "10 m/s", "6.3", "15"],
    ["**Total**", "", "", "", "**75**"],
], size=15, align=[L, R, R, R, R])
textbox(s, 7.0, 1.25, 5.8, 0.5, [("h", "Wall time per run (s), batch of 22")])
table(s, 7.0, 1.85, [2.3, 1.15, 1.15, 1.2], [
    ["Point", "AODV", "OLSR", "DSDV"],
    ["25 n, 0 m/s", "4", "3", "3"],
    ["50 n, 0 m/s", "16", "15", "19"],
    ["50 n, 1 m/s", "39", "26", "34"],
    ["50 n, 10 m/s", "69", "25", "31"],
    ["100 n, 0 m/s", "86", "93", "152"],
], size=15, align=[L, R, R, R])
textbox(s, 0.5, 4.55, 12.3, 2.4, [
    ("b", "Whole matrix: **154 s** (initial roadmap estimate: 375 min serial). + 75 runs Ext. B, + 75 runs Ext. C."),
    ("b", "Warm-up check 20 s vs 40 s on all runs: PDR changes ≤ 1.9 pp, p95 and NRL < 7 % → **20 s kept** for every protocol."),
    ("b", "Sanity: 2 nodes in range → 56/56 delivered, 1 hop, 0.336 ms; 3580 packets offered after warm-up in every run."),
])

# ================================================================== 6. topology
s = new_slide("Static networks: the topology decides the PDR",
              "Presenter: Ermilios. Seed 1. At 25 nodes the graph has many components: only 1 of 10 flows has a path. "
              "Across seeds: 36 % / 80 % / 100 % of the offered packets have a path. Over those packets every protocol "
              "delivers 94.7-100 %, OLSR 100 % at every density. Partitioned seeds are reported, never dropped.")
picture(s, "fig_topology.png", 0.6, 1.2, w=12.1)
textbox(s, 0.5, 5.6, 12.3, 1.4, [
    ("b", "Packets with a path: **36 %** (25 nodes, 10–60 % by seed), **80 %** (50 nodes), **100 %** (100 nodes)."),
    ("b", "Over packets that had a path, every protocol delivers **94.7–100 %**; OLSR **100 %** at every density."),
])

# ================================================================== 7. PDR
s = new_slide("Delivery ratio vs density and speed (Q1, Q2, Q3)",
              "Presenter: Ermilios. Top: plain PDR, huge CIs at 25/50 nodes = partitions. Bottom: PDR over connected "
              "packets, CIs collapse. Speed sweep: at 10 m/s a path exists for 95 % of the packets, so the drop is the protocols.")
picture(s, "fig_pdr.png", 0.45, 1.2, w=7.7)
picture(s, "fig_pdr_conn.png", 0.45, 4.15, w=7.7)
textbox(s, 8.75, 1.3, 4.1, 5.6, [
    ("h", "Density (0 m/s)"),
    ("bs", "Wide CIs (±17–29 pp) come from partitions, not from the protocols."),
    ("bs", "Removing packets without a path: 94.7–100 %."),
    ("h", "Speed (50 nodes)"),
    ("bs", "10 m/s: a path exists for **95 %** of the packets."),
    ("bs", "AODV **59.3 ± 5.4 %**"),
    ("bs", "OLSR **22.7 ± 5.7 %**"),
    ("bs", "DSDV **21.8 ± 5.8 %**"),
])

# ================================================================== 8. mobility
s = new_slide("Why mobility separates the protocols",
              "Presenter: Lupu. At 10 m/s, relative speeds up to 20 m/s vs 100 m range -> links last seconds. "
              "OLSR keeps a neighbour 6 s after its last HELLO, TC every 5 s; DSDV full tables every 15 s -> stale next hops, "
              "MAC retries then drop. Only short routes work (1.7-1.9 hops). ns-3 AODV listens to the Wi-Fi MAC DroppedMpdu trace "
              "-> immediate RERR + new RREQ, keeps 3.1-hop routes, pays NRL 26 and p95 219 ms.")
G = GREEN
table(s, 0.5, 1.35, [1.0, 1.15, 1.35, 1.65, 1.05, 1.05], [
    ["Speed", "Protocol", "PDR %", "PDR_conn %", "Hops", "NRL"],
    ["0 m/s", "AODV", "76.1", "95.6", "3.83", "5.9"],
    ["", "OLSR", "80.0", "100.0", "3.78", "2.6"],
    ["", "DSDV", "76.3", "95.1", "4.21", "7.1"],
    ["1 m/s", "AODV", "87.1", "93.4", "3.03", "8.8"],
    ["", "OLSR", "81.7", "87.6", "2.65", "2.5"],
    ["", "DSDV", "76.0", "81.3", "2.82", "9.9"],
    ["10 m/s", "AODV", "**59.3**", "**61.5**", "3.08", "26.3"],
    ["", "OLSR", "22.7", "24.0", "1.88", "10.0"],
    ["", "DSDV", "21.8", "23.1", "1.72", "34.7"],
], size=14, row_h=0.4, align=[L, L, R, R, R, R])
textbox(s, 8.0, 1.25, 4.85, 5.7, [
    ("h", "Proactive: stale tables"),
    ("bs", "OLSR: HELLO 2 s, TC 5 s, neighbour held **6 s**."),
    ("bs", "DSDV: full table every **15 s**."),
    ("bs", "At 10 m/s the next hop is often already out of range → MAC retries → drop."),
    ("bs", "Only short routes survive: **1.7–1.9 hops** (vs 3.8–4.2 static)."),
    ("h", "Reactive: link-layer feedback"),
    ("bs", "ns-3 AODV listens to the MAC `DroppedMpdu` trace → RERR + new RREQ at once."),
    ("bs", "Price: NRL **26**, p95 delay **219 ms**."),
])

# ================================================================== 9. convergence
s = new_slide("Convergence and the warm-up decision",
              "Presenter: Ermilios. PDR per 10 s bin, 50 static nodes, mean of 5 seeds (ceiling 80 % = partitions). "
              "OLSR at its final value after 20 s, DSDV only after ~80 s (one hop per periodic update). AODV step at "
              "100-120 s = end of the ARP outage of seed 5 (flows to node 10 until 105.6 s), explained on the next slide. "
              "Warm-up 40 s would hide DSDV's slow convergence.")
picture(s, "fig_pdr_time_n50_s0.png", 0.4, 1.25, w=7.4)
textbox(s, 8.05, 1.25, 4.8, 3.3, [
    ("h", "What the bins show"),
    ("bs", "OLSR converges inside the 20 s warm-up."),
    ("bs", "DSDV needs **≈ 80 s**: one hop per update."),
    ("bs", "AODV: long outages in connected static networks (seed 5: nothing to node 10 until 105.6 s) → next slide."),
])
table(s, 8.05, 4.65, [2.7, 1.0, 1.1], [
    ["50 n, 0 m/s", "20 s", "40 s"],
    ["DSDV mean delay", "31.1 ms", "14.4 ms"],
    ["DSDV PDR", "76.3 %", "78.0 %"],
    ["max ΔPDR (all)", "", "1.9 pp"],
], size=14, row_h=0.4, align=[L, R, R])
textbox(s, 0.4, 5.05, 7.4, 1.9, [
    ("raw", "Decision: keep **20 s** for every protocol and report DSDV's slow convergence as a result, instead of hiding it with a longer warm-up.",
     17, DARK, False, L, False, 0)])

# ================================================================== 9b. ARP diagnosis
s = new_slide("Diagnosis of the AODV outages: ARP, not AODV",
              "Presenter: Lupu. Logging is compiled out of the optimized build -> separate debug worktree, reproduces the run "
              "bit by bit. AODV log: routes valid, packets reach node 22, no RERR. ARP log: node 22's 4 requests for node 10 "
              "unanswered -> dead entry -> 402 packets dropped by ARP for 100 s. PHY log at node 10: the retries of nodes 22 "
              "and 25 arrive 147 ns apart with equal power -> SNR 0 dB, both lost. Why synchronised: the same RREQ reached "
              "both at the same instant, both sent a gratuitous RREP, and ARP retries use one fixed 1 s timer without jitter. "
              "AODV never notices: drop before the MAC, HELLOs are broadcast. Causal test: DeadTimeout 1 s -> 100 %. "
              "Results keep ns-3 defaults; this is a simulator-stack interaction, not the AODV algorithm.")
textbox(s, 0.5, 1.25, 6.4, 5.7, [
    ("h", "Chain of events (50 n, seed 5)"),
    ("bs", "1.389 s: one RREQ reaches nodes 22 and 25 (neighbours of node 10) **62 ns apart** → both reply and look up ARP."),
    ("bs", "ARP retries: one timer, exactly **+1 s**, no jitter → 2.39 / 3.39 / 4.39 s both transmit at once."),
    ("bs", "At node 10: equal power, 147 ns apart → **SNR 0 dB**, both lost."),
    ("bs", "3 retries failed → entry **dead for 100 s** → 402 packets dropped by ARP."),
    ("bs", "AODV never notices: drop before the MAC, HELLOs keep the route alive."),
    ("h", "How we found it"),
    ("bs", "Separate ns-3 **debug build** (logging); identical results, then AODV, ARP and PHY logs."),
])
table(s, 7.2, 1.35, [2.0, 1.85, 1.75], [
    ["PDR_conn (%)", "default", "DeadTimeout 1 s"],
    ["AODV 50 n", "95.6", "**99.8**"],
    ["AODV 100 n", "94.7", "**99.4**"],
    ["AODV 10 m/s", "61.5", "65.4"],
    ["OLSR / DSDV static", "unchanged", "unchanged"],
], size=14, row_h=0.45, align=[L, R, R])
box(s, 7.2, 4.1, 5.6, 1.55, ["Causal test: seed 5 with DeadTimeout = 1 s", "PDR 90.5 % → 100 %; flows to node 10 work from 20 s",
                             "(diagnostic only – results keep the ns-3 defaults)"], size=16)
textbox(s, 7.2, 5.85, 5.6, 1.1, [("raw", "Simulator-stack interaction, not a property of the AODV algorithm.",
                                   16, GREY, False, L, False, 0)])

# ================================================================== 10. routing load
s = new_slide("What the delivery costs: routing load (Q4)",
              "Presenter: Filimon. NRL = control packets transmitted by all nodes (forwards included) / delivered data packets. "
              "OLSR lowest except 25 nodes (DSDV 2.7 vs 3.4). DSDV grows ~n^2: every node advertises one entry per node. "
              "Bytes vs packets: OLSR fewest but largest control packets (HELLO with all neighbours + TC).")
picture(s, "fig_nrl.png", 0.35, 1.2, w=8.2)
table(s, 0.6, 4.55, [2.0, 1.4, 2.1, 2.2], [
    ["100 nodes", "NRL", "Control kbit/s", "B / control pkt"],
    ["AODV", "15.1", "110", "48"],
    ["OLSR", "**4.4**", "192", "275"],
    ["DSDV", "30.3", "**314**", "66"],
], size=15, row_h=0.42, align=[L, R, R, R])
textbox(s, 8.75, 1.3, 4.1, 5.6, [
    ("h", "Findings"),
    ("bs", "OLSR: lowest NRL at every point except 25 nodes (MPR flooding, rate independent of traffic)."),
    ("bs", "DSDV grows fastest with density: 2.7 → 7.1 → 30.3."),
    ("bs", "Control traffic = **4.4–12.6×** the data (24.96 kbit/s at IP level) at 100 nodes."),
    ("bs", "AODV depends on traffic and breaks: 5.9 → 8.8 → **26.3** with speed."),
    ("bs", "Fewest packets ≠ fewest bytes."),
])

# ================================================================== 11. delay
s = new_slide("Delay: same floor, different tails",
              "Presenter: Ermilios. Median delay per hop count over all static runs: exactly 0.336 + 0.396 per extra hop, "
              "identical for the 3 protocols = 802.11g ERP-OFDM 6 Mbps on an idle channel. Frame 192 B -> 65 symbols x 4 us "
              "+ 20 us preamble + 6 us extension = 286 us; DIFS 50 us; per extra hop SIFS 10 + ACK 50 + DIFS 50 + 286. "
              "So the midterm p50 1.92 ms = 5 hops. DSDV mean 31 ms vs p95 3.4 ms: a few packets wait seconds in its queue.")
picture(s, "fig_delay_p95.png", 0.35, 1.2, w=8.2)
table(s, 0.6, 4.5, [2.3, 0.85, 0.85, 0.85, 0.85, 0.85, 0.85], [
    ["Hops", "1", "2", "3", "4", "5", "6"],
    ["median (ms)", "0.336", "0.732", "1.128", "1.525", "1.921", "2.317"],
], size=15, row_h=0.42, align=[L, R, R, R, R, R, R])
textbox(s, 0.6, 5.45, 7.8, 1.5, [
    ("raw", "d(h) = 336 µs + 396 µs · (h − 1)   –  802.11g, 6 Mbps, idle channel", 17, BLUE, True, L, False, 0),
    ("raw", "DIFS 50 + frame 286 µs; per extra hop + SIFS 10 + ACK 50 + DIFS 50 + 286 µs", 15, GREY, False, L, False, 50800),
])
textbox(s, 8.75, 1.3, 4.1, 5.6, [
    ("h", "Findings"),
    ("bs", "Median identical for all protocols = MAC timing × hops."),
    ("bs", "Protocols differ only in the **tail** (p95)."),
    ("bs", "AODV at 10 m/s: p95 **219 ms** (buffered during route discovery)."),
    ("bs", "DSDV static: mean 31 ms vs p95 3.4 ms → report percentiles, not only the mean."),
])

# ================================================================== 12. energy
s = new_slide("Extension B: radio energy per delivered packet",
              "Presenter: Lupu. Idle listening: 0.273 A x 3 V = 0.819 W per radio; Tx/Rx add < 1 %. So J per packet "
              "follows how many packets are delivered. Above-idle energy = cost of control + forwarding, ranks like NRL. "
              "Engineering issue: ns-3 WifiRadioEnergyModel cancels/re-schedules a switch-to-off event at every PHY state "
              "change; cancelled events stay until their time (~8000 s) -> memory grew, 22 parallel runs froze WSL. "
              "--energy=phy: same formula from the PHY State trace, identical on 6 validation runs, 64 MB.")
picture(s, "fig_mj_comm_per_pkt.png", 0.35, 1.2, w=8.2)
table(s, 0.6, 4.5, [2.2, 1.35, 1.35, 1.35], [
    ["mJ above idle / pkt", "AODV", "OLSR", "DSDV"],
    ["100 n, 0 m/s", "**13.5**", "20.5", "32.5"],
    ["50 n, 10 m/s", "**18.2**", "31.2", "42.7"],
], size=15, row_h=0.42, align=[L, R, R, R])
textbox(s, 0.6, 5.85, 7.9, 1.1, [("raw", "Total radio energy: 0.82 W per node at every point → idle listening = **> 99 %** of the energy.",
                                   16, GREY, False, L, False, 0)])
textbox(s, 8.75, 1.3, 4.1, 5.6, [
    ("h", "Findings"),
    ("bs", "J per delivered packet follows the PDR, not the protocol."),
    ("bs", "Above idle: DSDV most expensive in dense / mobile networks, AODV cheapest (except 25 nodes)."),
    ("h", "Engineering"),
    ("bs", "ns-3 `WifiRadioEnergyModel` grew in memory → batch froze WSL."),
    ("bs", "Our `--energy=phy`: same formula from the PHY state trace, **identical** on 6 runs, 64 MB."),
])

# ================================================================== 13. bursts
s = new_slide("Extension C: bursty traffic (Q5)",
              "Presenter: Ermilios. 30 packets at 10 Hz every 30 s per flow; 10 flows start within 1 s -> 100 pkt/s for 3 s, "
              "then 27 s silence. AODV ActiveRouteTimeout = 3 s (ns-3 default) -> route expired at every burst; first packet "
              "waits 413 ms, back to the 802.11 floor after ~20 packets. 100 nodes: simultaneous RREQ floods, PDR 94.7 -> 88.0 %. "
              "OLSR keeps its routes. DSDV: first ~6 packets 100-300 ms, not investigated further.")
picture(s, "fig_burst_position_n50_s0.png", 0.35, 1.2, w=8.2)
table(s, 0.5, 4.4, [2.0, 2.0, 1.95, 1.95], [
    ["p95 (ms)  CBR → burst", "AODV", "OLSR", "DSDV"],
    ["50 n, 0 m/s", "2.9 → **504**", "2.4 → 2.4", "3.4 → 3.3"],
    ["100 n, 0 m/s", "4.4 → **479**", "3.7 → 2.8", "9.4 → 9.3"],
    ["50 n, 10 m/s", "219 → **1116**", "18 → 14", "22 → 8"],
], size=14, row_h=0.42, align=[L, R, R, R])
textbox(s, 8.75, 1.3, 4.1, 5.6, [
    ("h", "Only AODV suffers"),
    ("bs", "27 s silence, but `ActiveRouteTimeout` = 3 s → every burst starts without a route."),
    ("bs", "1st packet waits **413 ms**; normal after ≈ 20 packets."),
    ("bs", "100 nodes: PDR 94.7 → **88.0 %** (RREQ floods collide)."),
    ("bs", "OLSR unaffected: routes kept during the silence."),
])

# ================================================================== 14. conclusions
s = new_slide("Answers and conclusions",
              "Presenter: Ermilios. One sentence per question, then the limitations honestly.")
textbox(s, 0.5, 1.25, 7.6, 5.75, [
    ("bx", "**Q1 density:** PDR rises to 95–100 %; control load rises too – DSDV NRL 30 at 100 nodes, OLSR 4.4."),
    ("bx", "**Q2 mobility:** at 10 m/s only AODV survives (59 % vs 22–23 %) thanks to link-layer feedback."),
    ("bx", "**Q3 topology vs protocol:** static losses are mostly partitions; mobile losses are the protocols."),
    ("bx", "**Q4 cost:** OLSR cheapest and lowest tails; AODV pays floods and buffering delay; DSDV costliest, slowest to converge."),
    ("bx", "**Q5 bursts:** route expiry delays AODV's first packets by 0.2–0.4 s; proactive protocols unaffected."),
])
b = rect(s, 8.45, 1.35, 4.38, 5.5, BOXFILL)
textbox(s, 8.6, 1.45, 4.1, 5.3, [
    ("h", "Limitations"),
    ("bs", "Ideal range model: no fading."),
    ("bs", "ns-3 default protocol timers only."),
    ("bs", "5 seeds: wide CIs at 25/50 nodes."),
    ("bs", "ns-3 stack defaults kept (ARP 100 s)."),
    ("h", "Next steps"),
    ("bs", "Matrix with realistic ARP timers."),
    ("bs", "OLSR/AODV timer sensitivity."),
    ("bs", "Log-distance channel; Ext. A."),
])

# ================================================================== 15. roadmap
s = new_slide("Progress against the roadmap and contributions",
              "Presenter: Filimon. Everything committed in the roadmap is done; nothing was cut. Commit history of the three "
              "accounts + NOTES.md decision log document who did what. Use of the AI assistant is declared in the report.")
table(s, 0.5, 1.35, [3.6, 2.4], [
    ["Phase / item", "Status"],
    ["P0–P2 foundations, baseline", "Done (midterm)"],
    ["P3 core matrix, 75 runs", "**Done**"],
    ["P4 analysis + report", "**Done**"],
    ["Ext. B energy", "**Done**"],
    ["Ext. C bursty traffic", "**Done**"],
    ["One-command reproduction", "**Done**"],
    ["Cut from the scope", "nothing"],
], size=15, align=[L, L])
table(s, 6.8, 1.35, [2.2, 3.83], [
    ["Member", "Final-phase work"],
    ["Lupu", "hop count, positions, Ext. B/C code, energy fix"],
    ["Filimon", "run_matrix.sh, reproduce_all.sh, raw logs, README"],
    ["Ermilios", "analyze_*.py, CIs, PDR_conn, warm-up study, report"],
], size=14, row_h=0.55, align=[L, L])
# (ARP diagnosis: Lupu debug build + logs, Ermilios comparison script)
textbox(s, 6.8, 3.75, 6.0, 3.2, [
    ("h", "Changes since the midterm"),
    ("bs", "New KPI: PDR over connected packets (BFS)."),
    ("bs", "Energy from the PHY state trace (ns-3 model leaked memory)."),
    ("bs", "Warm-up checked on all runs, 20 s kept."),
    ("bs", "Bug found: sink logs 108 B (header removed) → bytes from `_tx.csv`."),
    ("bs", "AODV outages traced to ARP dead entries (debug build)."),
])

# ================================================================== 16. demo
s = new_slide("Live demo",
              "Presenter: Filimon. 1) one 50-node OLSR run at 10 m/s (~8 s, PDR 23 %), show the CSV; 2) FROM_LOGS=1 reproduce_all.sh "
              "regenerates every figure from the logs in ~20 s; 3) open plots/matrix/fig_pdr.png. "
              "Backup if something fails: the PNGs are already in plots/.")
textbox(s, 0.5, 1.35, 12.3, 0.5, [("raw", "1. One simulation (≈ 10 s) and its per-packet log:", 18, DARK, False, L, False, 0)])
code_box(s, 0.9, 1.9, 11.9, 1.3, [
    "cd ~/project_dc/ns-3-dev && mkdir -p /tmp/demo",
    './ns3 run "manet-compare --protocol=olsr --nodes=50 --speed=10 --run=1 --outDir=/tmp/demo"',
    "head /tmp/demo/olsr_n50_s10_r1_rx.csv",
])
textbox(s, 0.5, 3.4, 12.3, 0.5, [("raw", "2. Every figure and table of the report from the raw logs (≈ 20 s):", 18, DARK, False, L, False, 0)])
code_box(s, 0.9, 3.95, 11.9, 0.95, [
    "cd ~/project_dc/project_3_manet-ns3_unstpb_etti",
    "FROM_LOGS=1 ./reproduce_all.sh",
])
textbox(s, 0.5, 5.1, 12.3, 1.2, [
    ("raw", "3. Open `plots/matrix/` and `report/main.pdf`.   Full re-run from scratch: `./reproduce_all.sh` (≈ 6 min, 225 runs).",
     18, DARK, False, L, False, 0)])

# ================================================================== 17. questions
s = new_slide(None, "All: Q&A. Each member answers on their own part; everyone can explain the whole pipeline.")
textbox(s, 0.5, 2.4, 12.33, 1.2, [("raw", "Questions?", 54, BLUE, True, C, False, 0)], anchor=MSO_ANCHOR.MIDDLE)
rect(s, 5.17, 3.75, 3.0, 0.03, BLUE)
textbox(s, 0.5, 4.0, 12.33, 0.5, [("raw", "github.com/whitezxx/project_3_manet-ns3_unstpb_etti", 18, GREY, False, C, False, 0)])
textbox(s, 0.5, 4.55, 12.33, 0.5, [("raw", "Lupu Gabriel-Irinel · Filimon Alexandra-Elena · Ermilios Ilias-Alexandros",
                                     16, LIGHT, False, C, False, 0)])

finish()
prs.save(OUT)
print("saved", OUT, len(slides), "slides")
