"""Build the final-project deck (Final_Presentation.pptx) on the HW1 template, as the HW1 and paper decks.

Structure follows the course's suggested project outline (115_1_STD_Final_Presentation.pdf p.5): title / presenter,
introduction & task definition, HW1 dataset & preprocessing & representation, methodology & implementation,
experimental setup & baselines, results & analysis, discussion & conclusion; an appendix holds the tuning details.
First draft (2026-12-10): every result slide is written from the evaluation outputs under runs/ (numbers copied in by
hand, checked against runs/*/test_summary.csv); the method names and the main / appendix split are to be settled
with the user. Speaker notes hold the details that are not on the slides.

Inputs: figures/ (python make_figures.py), ../../paper/figures (paper figures cropped for the paper deck),
        ../../../HW1/report/figures and formulas (HW1's figures and formulas), ../../paper/formulas
Slide text markup: **bold**, [text](url) hyperlink, _{sub}, ^{sup}, $1e-3$ (a built-in equation 1×10^-3).
Run: python make_figures.py && python build_pptx.py [--full] [out.pptx]
Default is the talk version (12-16 trim: architecture into the overview notes, the two adaptations on one slide,
random 50% merged into the main table; no split / sampling-rate / limitations slides, a shorter appendix).
--full builds the complete 49-slide deck to Final_Presentation_full.pptx.
"""
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from lxml import etree  # noqa: E402
from PIL import Image  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.dml import MSO_THEME_COLOR  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE_TYPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TEMPLATE = ROOT / "HW1" / "report" / "template.pptx"
FIG, FORM = HERE / "figures", HERE / "formulas"
PAPER_FIG, PAPER_FORM = ROOT / "Final" / "paper" / "figures", ROOT / "Final" / "paper" / "formulas"
HW1_FIG, HW1_FORM = ROOT / "HW1" / "report" / "figures", ROOT / "HW1" / "report" / "formulas"
FULL = "--full" in sys.argv
_args = [a for a in sys.argv[1:] if a != "--full"]
OUT = Path(_args[0]) if _args else HERE / ("Final_Presentation_full.pptx" if FULL else "Final_Presentation.pptx")
_me = ROOT / "personal.json"  # presenter's name and student ID; kept out of git
ME = json.loads(_me.read_text(encoding="utf-8")) if _me.exists() else {"name": "（姓名）", "student_id": "（學號）"}
PRESENTER = f"{ME['name']}　{ME['student_id']}"
TEAL, ROW_ALT, WHITE = RGBColor(0x4D, 0xB6, 0xAC), RGBColor(0xF3, 0xF3, 0xF3), RGBColor(0xFF, 0xFF, 0xFF)
FOCUS, MUTED_TXT = RGBColor(0xDF, 0xF1, 0xEF), RGBColor(0x8C, 0x8C, 0x8C)  # table focus rows / the rest
L, W, TOP, BOTTOM = 0.34, 9.32, 1.38, 5.05  # content box (inches)
SLDNUM = ('<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
          'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
          '<p:nvSpPr><p:cNvPr id="{id}" name="Slide Number {id}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
          '<p:nvPr><p:ph type="sldNum" idx="12"/></p:nvPr></p:nvSpPr><p:spPr/>'
          '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="r"/>'
          '<a:fld id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum"><a:rPr lang="zh-TW"/><a:t>{n}</a:t></a:fld>'
          '<a:endParaRPr lang="zh-TW"/></a:p></p:txBody></p:sp>')

FORMULAS = {
    "f_scale": r"$W_t\cdot\frac{\Delta t}{20}\ =\ \left(\frac{W_t}{20}\right)\cdot\Delta t$",
    "f_lossd": r"$\mathcal{L}=\frac{1}{|M|}\sum_{i\in M}\frac{\|\hat{p}_i-p_i\|_2}{100\ \mathrm{m}}$",
    "f_lossm": r"$\mathcal{L}=\frac{1}{|M|}\sum_{i\in M}\|\hat{p}_i-p_i\|_2$",  # talk version: the / 100 m unit left to the notes
}


def render_formulas():
    FORM.mkdir(exist_ok=True)
    plt.rcParams.update({"mathtext.fontset": "stix", "font.family": "STIXGeneral"})
    for name, tex in FORMULAS.items():
        fig = plt.figure(figsize=(0.01, 0.01))
        fig.text(0, 0, tex, fontsize=30, color="#1C2333")
        fig.savefig(FORM / f"{name}.png", dpi=150, transparent=True, bbox_inches="tight", pad_inches=0.06)
        plt.close(fig)


render_formulas()
prs = Presentation(TEMPLATE)
for sid in list(prs.slides._sldIdLst):  # drop the template's sample slides, keep its layouts
    prs.part.drop_rel(sid.rId)
    prs.slides._sldIdLst.remove(sid)
LAY = {lay.name: lay for lay in prs.slide_layouts}


def ph(slide, idx):
    return next(p for p in slide.placeholders if p.placeholder_format.idx == idx)


MARKUP = re.compile(r"\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)|([_^])\{([^}]*)\}|\$(\d+)e-(\d+)\$")
MATH = []  # (mantissa run, exponent run, mantissa, exponent): fallback runs that become an equation on save


def add_run(paragraph, text, bold=None, link=None, baseline=None):
    r = paragraph.add_run()
    r.text = text
    if bold:
        r.font.bold = True
    if link:
        r.hyperlink.address = link
    if baseline:
        r.font._rPr.set("baseline", baseline)
    return r


def rich(paragraph, text, bold=None):
    """Write text into a paragraph: **x** bold, [x](url) a hyperlink, _{x} subscript, ^{x} superscript."""
    pos = 0
    for m in MARKUP.finditer(text):
        if m.start() > pos:
            add_run(paragraph, text[pos:m.start()], bold)
        if m.group(1) is not None:
            rich(paragraph, m.group(1), bold=True)
        elif m.group(2) is not None:
            add_run(paragraph, m.group(2), bold, link=m.group(3))
        elif m.group(6) is not None:  # plain-text fallback 1×10⁻³ for apps without equations (e.g. Google Slides)
            a = add_run(paragraph, f"{m.group(6)}×10", bold)
            b = add_run(paragraph, f"−{m.group(7)}", bold, baseline="30000")
            MATH.append((a._r, b._r, m.group(6), m.group(7)))
        else:
            add_run(paragraph, m.group(5), bold, baseline="-25000" if m.group(4) == "_" else "30000")
        pos = m.end()
    if pos < len(text):
        add_run(paragraph, text[pos:], bold)


def fill(tf, lines):
    """Lines are strings (level 0) or (level, text) tuples."""
    for n, line in enumerate(lines):
        level, text = line if isinstance(line, tuple) else (0, line)
        p = tf.paragraphs[0] if n == 0 else tf.add_paragraph()
        if n == 0:
            p.text = ""
        p.level = level
        rich(p, text)


def place(shape, left, top, width, height):
    shape.left, shape.top, shape.width, shape.height = Inches(left), Inches(top), Inches(width), Inches(height)


def ratio(path):
    w, h = Image.open(path).size
    return w / h


def picture(slide, path, left, top, width=None, height=None):
    r = ratio(path)
    if width is None:
        width = height * r
    if height is None:
        height = width / r
    return slide.shapes.add_picture(str(path), Inches(left), Inches(top), Inches(width), Inches(height))


def formula(slide, path, left, top, scale=0.8):
    """A rendered formula (30 pt at 150 dpi) at about the body text size."""
    w, _ = Image.open(path).size
    return picture(slide, path, left, top, width=w / 150 * scale)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def table(slide, rows, left, top, width, col_w, row_h=0.36, header="row", header_rows=1, font_size=None, focus=None,
          breaks=()):
    """header="row": teal first header_rows rows; header="col": teal first column. Cells take the slide markup;
    "\n" in a cell starts a new paragraph. font_size (pt) overrides the template's table text size.
    focus: row indices to stand out (light teal fill); the other body rows get muted grey text.
    breaks: row indices that start a new group of rows (a teal line above them)."""
    heights = row_h if isinstance(row_h, list) else [row_h] * len(rows)
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(left), Inches(top), Inches(width), Inches(sum(heights)))
    t = shape.table
    if header == "col":
        t.first_row = False
    for j, cw in enumerate(col_w):
        t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        t.rows[i].height = Inches(heights[i])
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            for n, part in enumerate(str(val).split("\n")):
                rich(cell.text_frame.paragraphs[0] if n == 0 else cell.text_frame.add_paragraph(), part)
            head = (i < header_rows) if header == "row" else (j == 0)
            cell.fill.solid()
            alt = i % 2 == ((header_rows % 2) if header == "row" else 1)
            cell.fill.fore_color.rgb = TEAL if head else FOCUS if focus and i in focus else (ROW_ALT if alt else WHITE)
            for r in (r for p in cell.text_frame.paragraphs for r in p.runs):
                if font_size:
                    r.font.size = Pt(font_size)
                if head:
                    r.font.color.rgb = WHITE
                    r.font.bold = True
                elif focus and i not in focus:
                    r.font.color.rgb = MUTED_TXT
                elif r.hyperlink.address is None:
                    r.font.color.theme_color = MSO_THEME_COLOR.DARK_2
    for i in breaks:  # the line on both sides of the edge, so the table style cannot cover it
        for j in range(len(rows[0])):
            for cell, tag in ((t.cell(i - 1, j), "a:lnB"), (t.cell(i, j), "a:lnT")):
                ln = etree.Element(qn(tag), w=str(Pt(1.5)))
                etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr"), val=str(TEAL))
                cell._tc.get_or_add_tcPr().insert(0, ln)  # border elements precede the cell fill
    if header == "row" and header_rows > 1:
        merge_header(t, rows, header_rows)
    return shape


def merge_header(t, rows, header_rows):
    """Upper header rows: a label followed by "" spans those columns (centred).
    A label above "" in every lower header row spans down (vertically centred)."""
    for i in range(header_rows - 1):
        j = 0
        while j < len(rows[i]):
            k = j + 1
            while rows[i][j] != "" and k < len(rows[i]) and rows[i][k] == "":
                k += 1
            if k - j > 1:
                t.cell(i, j).merge(t.cell(i, k - 1))
                t.cell(i, j).text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
            j = k
    for j in range(len(rows[0])):
        if rows[0][j] != "" and all(rows[i][j] == "" for i in range(1, header_rows)) \
                and (j + 1 == len(rows[0]) or rows[0][j + 1] != ""):
            t.cell(0, j).merge(t.cell(header_rows - 1, j))
            t.cell(0, j).vertical_anchor = MSO_ANCHOR.MIDDLE


def title_slide(title, subtitle_lines, note=""):
    s = prs.slides.add_slide(LAY["TITLE"])
    s.shapes.title.text = title
    fill(ph(s, 1).text_frame, subtitle_lines)
    notes(s, note)
    return s


def section(title, note=""):
    s = prs.slides.add_slide(LAY["SECTION_HEADER"])
    s.shapes.title.text = title
    notes(s, note)
    return s


def bullets(title, lines, body_box=None, note=""):
    s = prs.slides.add_slide(LAY["TITLE_AND_BODY"])
    s.shapes.title.text = title
    body = ph(s, 1)
    fill(body.text_frame, lines)
    if body_box:
        place(body, *body_box)
    notes(s, note)
    return s


def title_only(title, note=""):
    s = prs.slides.add_slide(LAY["TITLE_ONLY"])
    s.shapes.title.text = title
    notes(s, note)
    return s


def table_slide(title, rows, col_w, lines=(), row_h=0.36, note="", header="row", header_rows=1, font_size=None,
                focus=None, breaks=()):
    """A table at the top of the content box, optional bullets below it."""
    heights = row_h if isinstance(row_h, list) else [row_h] * len(rows)
    top = TOP + sum(heights) + 0.15
    s = bullets(title, list(lines), body_box=(L, top, W, BOTTOM - top), note=note) if lines else title_only(title, note)
    table(s, rows, L, TOP, W, col_w, row_h=heights, header=header, header_rows=header_rows, font_size=font_size,
          focus=focus, breaks=breaks)
    return s


def fig_text(title, img, lines, img_w=None, img_h=None, note=""):
    """Figure on the left, the two-column layout's right text column next to it."""
    s = prs.slides.add_slide(LAY["TITLE_AND_TWO_COLUMNS"])
    s.shapes.title.text = title
    left_col = ph(s, 1)
    left_col._element.getparent().remove(left_col._element)
    r = ratio(img)
    h = min(img_h if img_h else img_w / r, BOTTOM - TOP)
    w = h * r
    picture(s, img, L, TOP + (BOTTOM - TOP - h) / 2, width=w, height=h)
    col = ph(s, 2)
    x = L + w + 0.25
    place(col, x, TOP, L + W - x, BOTTOM - TOP)
    fill(col.text_frame, lines)
    notes(s, note)
    return s


def fig_caption(title, img, lines, img_h, note=""):
    """Figure across the top (centred, height img_h), bullets in the space below it."""
    r = ratio(img)
    w = min(W, img_h * r)
    h = w / r
    top = TOP + h + 0.1
    s = bullets(title, lines, body_box=(L, top, W, BOTTOM - top), note=note)
    picture(s, img, L + (W - w) / 2, TOP, width=w)
    return s


NS_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS_A14 = "http://schemas.microsoft.com/office/drawing/2010/main"
NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def _omml(mant, exp, rpr):
    """1×10^-exp as an inline PowerPoint equation; every math run takes the text run's formatting in Cambria Math."""
    def run(text):
        r = etree.SubElement(etree.Element("x"), f"{{{NS_M}}}r")
        r.append(styled())
        etree.SubElement(r, f"{{{NS_M}}}t").text = text
        return r

    def styled():
        x = etree.fromstring(etree.tostring(rpr)) if rpr is not None else etree.Element(qn("a:rPr"))
        for old in x.findall(qn("a:latin")):
            x.remove(old)
        x.set("i", "0")
        etree.SubElement(x, qn("a:latin"), typeface="Cambria Math")
        return x

    m = etree.Element(f"{{{NS_A14}}}m", nsmap={"a14": NS_A14})
    om = etree.SubElement(m, f"{{{NS_M}}}oMath", nsmap={"m": NS_M})
    om.append(run(f"{mant}×"))
    sup = etree.SubElement(om, f"{{{NS_M}}}sSup")
    ctrl = etree.SubElement(etree.SubElement(sup, f"{{{NS_M}}}sSupPr"), f"{{{NS_M}}}ctrlPr")
    ctrl.append(styled())
    etree.SubElement(sup, f"{{{NS_M}}}e").append(run("10"))
    etree.SubElement(sup, f"{{{NS_M}}}sup").append(run(f"−{exp}"))
    return m


def equations(slide):
    """Shapes holding $..e-..$ markup become mc:AlternateContent: the a14 equation version for PowerPoint, the plain
    text version (1×10 with a superscript −3) as the fallback, the way PowerPoint itself stores equations."""
    for el in list(slide.shapes._spTree):
        runs = list(el.iter(qn("a:r")))
        hits = [(runs.index(a), runs.index(b), mant, exp) for a, b, mant, exp in MATH
                if any(a is r for r in runs)]
        if not hits:
            continue
        choice_el = etree.fromstring(etree.tostring(el))
        copy_runs = list(choice_el.iter(qn("a:r")))
        for ia, ib, mant, exp in hits:
            a, b = copy_runs[ia], copy_runs[ib]
            a.addprevious(_omml(mant, exp, a.find(qn("a:rPr"))))
            a.getparent().remove(a)
            b.getparent().remove(b)
        alt = etree.Element(f"{{{NS_MC}}}AlternateContent", nsmap={"mc": NS_MC})
        el.addprevious(alt)
        choice = etree.SubElement(alt, f"{{{NS_MC}}}Choice", nsmap={"a14": NS_A14}, Requires="a14")
        choice.append(choice_el)
        etree.SubElement(alt, f"{{{NS_MC}}}Fallback").append(el)


def eda_slide(title, img, lines, example, col_w, img_w, row_h=0.32, note=""):
    """HW1 EDA figure top left, its bullets to the right, a table of real records from the data underneath."""
    s = prs.slides.add_slide(LAY["TITLE_AND_TWO_COLUMNS"])
    s.shapes.title.text = title
    left_col = ph(s, 1)
    left_col._element.getparent().remove(left_col._element)
    heights = [row_h] * len(example)
    avail = BOTTOM - TOP - sum(heights) - 0.15
    r = ratio(img)
    w, h = img_w, img_w / r
    if h > avail:
        h, w = avail, avail * r
    picture(s, img, L, TOP, width=w, height=h)
    col = ph(s, 2)
    x = L + w + 0.2
    place(col, x, TOP - 0.05, L + W - x, h + 0.1)
    fill(col.text_frame, lines)
    table(s, example, L, BOTTOM - sum(heights), W, col_w, row_h=heights)
    notes(s, note)
    return s


def move(shape, left=None, top=None):
    """Nudge a placed shape (layout tweaks the user made by hand in Final_Presentation_modify.pptx, 12-16)."""
    if left is not None:
        shape.left = Inches(left)
    if top is not None:
        shape.top = Inches(top)


def pictures(slide):
    return [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]


def add_slide_number(slide, n):
    ids = [int(e.get("id")) for e in slide.shapes._spTree.iter(qn("p:cNvPr"))]
    slide.shapes._spTree.append(etree.fromstring(SLDNUM.format(id=max(ids) + 1, n=n)))


F = lambda n: FIG / f"{n}.png"  # noqa: E731
PF = lambda n: PAPER_FIG / f"{n}.png"  # noqa: E731

# ================================================================ title
title_slide("UniTraj for Sparse Bus GPS Trajectory Recovery",
            ["Final Project", f"報告人：{PRESENTER}"],
            "期末專題把上次報告的 UniTraj 套到 HW1 收集的高雄公車 GPS，做 trajectory recovery，並和 HW1 的 HMM 地圖匹配比較。")
bullets("Outline", [
    "01　Introduction & Task Definition",
    "02　HW1 Dataset, Preprocessing & Representation",
    "03　Methodology & Implementation",
    "04　Experimental Setup & Baselines",
    "05　Results & Analysis",
    "06　Discussion & Conclusion",
    "Appendix",
])

# ================================================================ 01 introduction
section("01　Introduction & Task Definition")
s = title_only("UniTraj Overview", note="圖取自論文 Figure 1：左邊是資料收集（WorldTrace，70 國、245 萬條軌跡），"
                                        "中間是 pre-training strategy 與模型，右邊是 downstream tasks。"
                                        "ATR（Adaptive Trajectory Resampling）讓模型適應不同的 sampling rate；"
                                        "STM（Self-supervised Trajectory Masking）學習重建 masked points。"
                                        "模型是 encoder–decoder Transformer，接 adapter 做 recovery、prediction 等任務。"
                                        "本專題只做 recovery，使用官方程式與 pre-trained weights（model.pt）。"
                                        + ("" if FULL else
                                           "架構（論文 Figure 8）：Encoder 8 blocks 只處理 visible points；Decoder 4 blocks 把 visible 與 mask tokens "
                                           "依原順序排回，重建 masked points；RoPE self-attention、d = 128，共 2.38M parameters。"
                                           "架構與 pre-trained weights 都不改，只改輸入的 Δt 與 fine-tune 的 masking、loss。"))
picture(s, PF("paper_fig1_overview"), 0.37, 1.31, width=9.25)
bullets("Motivation & Objectives", [
    "**資料**：台灣能公開取得的 GPS 軌跡有限，公車動態（TDX）可長期收集；中山大學在高雄 → 以**高雄公車**為對象，約 60 秒一點、常斷訊",
    "**方法**：HW1 以 **HMM 地圖匹配**（需要路網）還原缺漏的點；HW2 的 **UniTraj** 只用經緯度與時間",
    "**目標**",
    (1, "**Pre-training**：pre-trained weights 用於 60 秒公車資料的效果，以及所需的調整"),
    (1, "**與 HMM 比較**：不用路網的 UniTraj vs. 用路網的 HMM"),
    (1, "**Generalization**：不同日期（12/01）、城市（台北）" + ("、取樣率（30 s）" if FULL else "") + "與論文的 random 50% masking"),
], note="HW1 用 HMM 還原，MAE 比 linear 少 11–12%；但 HMM 主要減少 cross-track error（偏離道路），along-track（時間）幾乎沒改善"
         "（k = 4 時 HMM、Linear、Cubic spline 為 128–131 m）。UniTraj 從大量軌跡學移動規律，有機會改善時間方向的誤差，但它不知道路網。"
         "本專題把 UniTraj fine-tune 到 60 秒的公車資料，和 HW1 用路網的 HMM 比較。")
s = fig_caption("Task Definition", F("task_masking"), [
    "輸入：保留點的座標與時間；輸出：被遮點的座標（答案是真實 GPS 點）",
    "**Regular k**：每 k 點留 1 點；**Random 50%**：隨機遮一半（論文）",
], img_h=2.72, note="四張圖是同一趟 HW1 公車（橘20B，48 點）。所有方法在同一趟、同一組遮罩上比較。"
                    "Regular k 另外保留最後一點（HW1 的設定）。"
                    "Random 50% 的遮點數和 k = 2 相近，但會連續遮掉好幾點。")
move(pictures(s)[0], top=1.32)
move(ph(s, 1), top=4.09)

# ================================================================ 02 data
section("02　HW1 Dataset, Preprocessing & Representation")
table_slide("Datasets", [
    ["", "高雄 10/16–19（HW1）", "高雄 11/30–12/01", "台北 12/04"] if FULL else
    ["", "高雄 10/16–19（HW1）", "高雄 12/01", "台北 12/04"],
    ["用途", "訓練；Random-trip test", "Date split test（12/01）", "Cross-city test"] if FULL else
    ["用途", "訓練", "Test（抽 500 趟）", "Cross-city test（500 趟）"],
    ["輪詢", "每 60 s，2,549 次", "每 20 s → 模擬 60 s", "每 15 s → 模擬 60 s"],
    ["回報", "1,138,165 筆、780 台", "881,019 筆、780 台", "1,504,260 筆、2,900 台"] if FULL else
    ["回報", "1,138,165 筆、780 台", "446,316 筆、747 台", "1,504,260 筆、2,900 台"],
    ["HW1 清理後", "18,767 趟", "14,928 趟" if FULL else "7,591 趟", "24,808 趟"],
    ["符合評估條件", "9,729 趟", "12/01：3,473 趟" if FULL else "3,473 趟", "16,345 趟"],
], [1.6, 2.64, 2.48, 2.6], row_h=0.36, lines=[
    "**60 s 模擬**：只保留和上一次相隔 ≥ 55 s 的輪詢 → Δt 中位數 60 s、約 90% 在 50–70 s，和 10 月一致",
    "符合評估條件：研究範圍內、市區路線、≥ 30 點、沒有 > 90 秒的斷訊",
], note="來源：TDX 公車動態定時資料（A1），Python 輪詢全市快照，原始 JSON 不修改。10 月的資料與清理規則沿用 HW1。新資料原生的取樣比 10 月密，直接用會改變「每 k 點」代表的時間；"
        "模擬 60 秒輪詢（高雄 5,349 → 1,784 次、台北 3,471 → 870 次）後，k = 2、4、8 仍代表約 2、4、8 分鐘一點。"
        "研究範圍：高雄 120.25–120.43°E、22.53–22.80°N（553 km²）；台北 27 × 28 km。"
        "台北：HW1 的快線規則只對到內科快線（走市區道路），全部當市區路線；清理時重複 1.1%、範圍外 12 筆、速度尖峰 9 點（刪 7 趟）。"
        + ("11/30–12/01 的原生資料（約 30 s 一點）另用於 Sampling Rate 那頁：11/30 加入訓練、12/01 同一批 test 趟次的 30 s 版本。" if FULL else
           "12/01 的 500 趟是不同日期的 test（訓練只用 10 月）；台北的 500 趟取自依路線分組切出的 test 路線，路線不在任何訓練資料。"
           "11/30 也有收集（20 s 輪詢），只用在完整版的加入 30 s 資料實驗；清理是 11/30–12/01 一起跑，12/01 輪詢 2,678 → 893 次。"))
s = eda_slide("問題 A：取樣間隔不規則與傳輸中斷", F("eda_A"), [
    "標稱每 60 秒一筆，96.51% 的間隔在 45–90 s",
    "> 150 s 的間隔 4,903 次（705 台車）",
    "行駛中的傳輸斷訊 1,125 次（314 台）；其餘多為總站休息、收班",
], [
    ["行駛中斷訊", "路線", "前一點 GPSTime", "下一點 GPSTime", "間隔", "移動距離"],
    ["EAL-2975", "紅9A 旗津幹線", "10/17 11:09:41", "11:17:21", "460 s", "3.7 km"],
    ["KKA-8725", "96", "10/19 15:38:59", "15:50:19", "680 s", "4.7 km"],
], [1.5, 1.85, 1.95, 1.95, 0.9, 1.17], img_w=5.6,
    note="兩個實例都是同一路線、同一方向（去程），斷訊前後車子移動了 3.7–4.7 km（平均約 25–29 km/h），表示車在行駛中、只是沒有回報。"
         "清理時斷訊 > 300 s 就切開趟次；評估用的趟次不含 > 90 s 的斷訊。")
move(pictures(s)[0], 0.46, 1.55)
eda_slide("問題 B：重複回報與過期位置", F("eda_B"), [
    "1.98% 的回報重複（同車、同 GPSTime）：下一次輪詢重送 1.18%、同一次輪詢內重複 0.81%",
    "停紅燈、塞車時的新定位不算重複，全部保留",
    "平台保留車輛最後的位置，最舊約 2 小時",
], [
    ["實例", "路線", "輪詢時間", "回傳的 GPSTime"],
    ["759-V2：重送", "JOY H11", "10/19 10:38:02、10:39:02、10:40:02", "三次都是 10:36:50"],
    ["EAL-2710：過期", "橘11A", "10/18 20:25:07、20:26:07", "18:28:07（1 小時 57 分前）"],
], [1.9, 1.3, 3.4, 2.72], img_w=5.6,
    note="重送：同一筆紀錄（GPSTime、座標都相同）在之後的輪詢再出現，UpdateTime 每次更新。"
         "過期：平台持續回傳車輛最後一次的位置。清理時同車、同 GPSTime 只留一筆。"
         "HW1 報告寫「被下一次輪詢重送」；重算後 22,577 筆重複中 13,378 筆是跨輪詢重送、9,199 筆是同一次輪詢內重複。")
eda_slide("問題 C：物理上不合理的數值", F("eda_C"), [
    "市區路線推算車速 > 100 km/h 僅 217 對；國道快線的高速是真的",
    "Speed 是瞬時值，47.7% 為 0，常與位置不一致",
    "佔位座標 (111.111°E, 22.111°N) 30 筆；高雄範圍外 196 筆",
], [
    ["紅8A，10/17", "經緯度", "Speed 欄位", "與前一點距離", "推算車速"],
    ["09:49:23", "120.2994, 22.7192", "0 km/h", "8 m", "0.5 km/h"],
    ["09:50:09", "120.3714, 22.5728", "3 km/h", "17.8 km", "1,395 km/h"],
    ["09:51:02", "120.2994, 22.7192", "0 km/h", "17.8 km", "1,211 km/h"],
], [2.3, 2.2, 1.4, 1.7, 1.72], img_w=5.6,
    note="實例：EAL-5809（紅8A）在 09:43–09:52 之間，位置在相距約 18 km 的兩處之間跳動，回報的 Speed 欄位只有 0–3 km/h；原因無法從資料判斷。"
         "佔位座標的實例：多台車回報 (111.111109, 22.11111)，換算車速達數萬 km/h。"
         "清理時，進出皆 > 100 km/h 的點視為尖峰：尖峰 ≥ 5 次的車整台刪除，其餘只刪含尖峰的趟次。")
table_slide("Preprocessing", [
    ["步驟", "規則", "剩下"],
    ["原始回報", "—", "1,138,165 點"],
    ["1 去除重複", "同一筆紀錄（同車、同 GPSTime）只留一筆", "1,115,588 點"],
    ["2 無效座標", "佔位座標（22 點）；高雄市外框 120.1–121.1°E、22.4–23.5°N 以外（90 點）", "1,115,476 點"],
    ["3 時鐘偏差", "GPSTime 晚於輪詢 > 5 s，只標記", "標記 138 點"],
    ["4 切趟次", "斷訊 > 300 s 或換路線、方向就切", "22,222 趟"],
    ["5 速度尖峰", "依每台車 4 天內的尖峰次數：≥ 5 次的車刪除全部資料（9 台）；1–4 次的車只刪含尖峰的那一趟（20 趟）",
     "1,102,640 點"],
    ["6 總站等候", "頭尾停在 30 m 內只留出發／抵達點；中途停 ≥ 10 分鐘切開", "900,263 點"],
    ["7 過短趟次", "< 5 點，或移動範圍 < 300 m（停著的車）", "890,024 點、18,767 趟"],
], [1.9, 4.9, 2.52], row_h=[0.36, 0.36, 0.36, 0.55, 0.36, 0.36, 0.55, 0.55, 0.36],
    note="表格照 HW1 報告（步驟一：清理與切趟次）。速度尖峰：進出皆 > 100 km/h 的點。"
         "GPS 漂移不刪點，答案保留清理後的原始 GPS；時間軸一律用 GPSTime。"
         "同一套規則（HW1/scripts/gps_clean.py）也用在 11/30–12/01 的高雄資料與 12/04 的台北資料，只改輸入與輸出資料夾。")
s = bullets("Representation", [
    "座標：相對第一點的經緯度差，再用 repo 的 mean／std 正規化",
    "Δt：和前一點相差的秒數（第一點為 0）",
    "**Padding**：模型輸入固定 **200 個位置**，不足的補 0；同一 batch 每趟的遮點數須相同，不足的由 padding 位置補（不計 loss）",
], body_box=(L, TOP, W, 1.8), note="輸入格式照官方 TrajectoryDataset，讓 pre-trained weights 看到和 pre-training 相同的格式。"
        "為什麼補：官方模型與 pre-training 都是固定長度 200（trajectory_length = 200），一個 batch 也要同樣形狀，所以第 n 點之後的座標與 Δt 都補 0。"
        "Encoder 只處理可見點：官方程式把可見 token 打散後取前「200 − 遮點數」個，這個數字整個 batch 共用，所以同一 batch 每趟的遮點數必須相同。"
        "怎麼補：regular k 的遮點數隨趟長不同；取 batch 中最多的遮點數，其餘趟從 padding 位置補到一樣多（訓練時隨機挑、評估時取最前面的空位）。"
        "補上的位置不計 loss、也不計評估，真實的保留點一律可見；官方 dataset 也是這樣把遮點補到 100 個。"
        "訓練時超過 190 點的趟次切段，留至少 10 個 padding 位置可補。沒被選進遮罩的 padding 位置照官方做法，當作值為 0 的可見 token（官方模型沒有 attention mask）。")
formula(s, PAPER_FORM / "f_norm.png", L + 0.2, 3.05)
formula(s, PAPER_FORM / "f_embed.png", L + 0.2, 3.65)

# ================================================================ 03 method
section("03　Methodology & Implementation")
if FULL:
    s = fig_text("UniTraj Architecture", PF("paper_fig8_architecture"), [
        "Encoder（8 blocks）只處理 visible points",
        "Decoder（4 blocks）：visible＋mask tokens 依原順序排回，重建 masked points",
        "RoPE self-attention、d = 128，共 2.38M parameters",
    ], img_w=5.4, note="圖取自論文 Figure 8。使用官方程式與 model.pt；架構與 pre-trained weights 都不改，只改輸入的 Δt 與 fine-tune 的 masking、loss。")
    move(pictures(s)[0], top=1.58)
else:  # the two adaptations side by side, each with its formula underneath
    s = prs.slides.add_slide(LAY["TITLE_AND_TWO_COLUMNS"])
    s.shapes.title.text = "Adaptations"
    half = (W - 0.3) / 2
    for idx, x, lines in [
        (1, L, [
            "**Δt Scaling**",
            (1, "Δt：pre-training **1–15 s**，HW1 **60 s**"),
            (1, "直接輸入：zero-shot 約 **5.8 km**"),
            (1, "載入時 W_{t} ÷ 20（60 秒對到 3 秒）：zero-shot 129／191／308 m"),
        ]),
        (2, L + half + 0.3, [
            "**Masking & Loss**",
            (1, "論文：4 種 masking，遮 50%"),
            (1, "Fine-tune：只用 **regular k** 遮點，每個 batch 抽 k ∈ {2, 4, 8}"),
            (1, "Loss：被遮真實點 M 的**公尺距離**平均（即 MAE），取代論文的 MSE"),
        ]),
    ]:
        col = ph(s, idx)
        place(col, x, TOP, half, 2.85)
        fill(col.text_frame, lines)
        for para in col.text_frame.paragraphs:  # the two-column layout defaults to 14 / 12 pt and a 1" sub-indent
            sub = para.level > 0
            pPr = para._p.get_or_add_pPr()
            pPr.set("marL", str(Inches(0.62 if sub else 0.3)))
            pPr.set("indent", str(-Inches(0.27 if sub else 0.3)))
            for r in para.runs:
                r.font.size = Pt(16 if sub else 18)
    formula(s, FORM / "f_scale.png", L + 0.2, 4.2, scale=0.7)
    formula(s, FORM / "f_lossm.png", L + half + 0.5, 4.12, scale=0.7)
    notes(s, "Δt scaling：interval embedding 是 h_t = W_t Δt + b_t，所以 W_t (Δt/20) = (W_t/20) Δt，縮放可以併進權重，資料仍用原始秒數。"
             "這是遷移時的初始化選擇，不是資料處理；縮放不會讓 60 秒變成訓練分布內，移動規律仍要靠 fine-tune 學。"
             "對照組 Fine-tune w/o Δt scaling 不縮放。5.8 km 與 129／191／308 m（k = 2／4／8）都是 12/01 test 的 zero-shot。"
             "Masking：論文的 4 種是 Random、Block、Key Points、Last N，另有重抽樣；本專題只用和評估相同的 regular k，每趟隨機起點、頭尾保留。"
             "Encoder 要求同一 batch 遮點數相同：不足的以 padding 位置補，真實的保留點一律可見。"
             "Loss：M 是被遮的真實點，不含補上的 padding 位置，|M| 是個數；loss 就是這些點的 L2 距離（公尺，不平方）的平均，即 MAE。"
             "程式中另外除以 100 m（以 100 m 為單位，簡報公式省略），loss 約 1–3；AdamW 對 loss 乘上常數幾乎不變，會受影響的是 gradient clipping（clip 1.0 以梯度大小為準），"
             "直接用公尺時梯度大 100 倍、截斷的效果不同。沒有比較其他尺度。開根號前加 1×10⁻⁶，避免距離為 0 時梯度無限大。"
             "不用論文的 MSE：正規化座標一個單位在東西向約 5.1 km、南北向約 4.5 km，誤差不等於公尺，平方又放大大誤差；評估看的是公尺距離的平均。"
             "早期設定（學習率 1×10⁻⁴）下 tuning MAE：MSE 194.3、距離 190.7 m。")
if FULL:
    s = bullets("Adaptation 1：Δt Scaling", [
        "Pre-training 的資料重抽樣到約 1 Hz，Δt 約 **1–15 秒**；HW1 的 Δt 約 **60 秒**",
        "直接輸入 60 秒：zero-shot MAE 約 **5.8 km**（12/01 test）；縮放後 129／191／308 m（k = 2／4／8）",
        "載入 model.pt 時把 interval embedding 的權重 W_{t} 除以 20：等同把 60 秒對到 3 秒，資料仍用原始秒數",
        "之後由 fine-tune 學 60 秒的移動規律；對照組 **Fine-tune w/o Δt scaling** 不縮放",
    ], body_box=(L, TOP, W, 2.75), note="Interval embedding 是 h_t = W_t Δt + b_t，所以 W_t (Δt/20) = (W_t/20) Δt：縮放可以併進權重。"
                                       "這是遷移時的初始化選擇，不是資料處理；縮放不會讓 60 秒變成訓練分布內，移動規律仍要靠 fine-tune 學。")
    formula(s, FORM / "f_scale.png", L + 0.2, 4.25)
    s = bullets("Adaptation 2：Masking & Loss", [
        "論文：4 種 masking（Random、Block、Key Points、Last N）＋重抽樣；mask ratio 50%",
        "本專題 fine-tune：只用和評估相同的 **regular masking**，每個 batch 隨機抽 k ∈ {2, 4, 8}、每趟隨機起點；頭尾保留",
        "Encoder 要求同一 batch 遮點數相同：不足的以 padding 位置補，真實的保留點一律可見",
        "Loss：論文是正規化座標的 MSE；改成被遮真實點的**公尺距離**平均，和評估的 MAE 一致（tuning 194.3 → 190.7 m）",
    ], body_box=(L, TOP, W, 2.9), note="Loss 的比較是在早期設定（學習率 1×10⁻⁴）下做的：MSE 194.3、距離 190.7。距離除以 100 只是讓數值範圍接近 1。")
    formula(s, FORM / "f_lossd.png", L + 0.2, 4.35)
table_slide("Training Setup", [
    ["組別", "初始權重", "Δt", "訓練"],
    ["Zero-shot", "model.pt", "÷ 20", "不訓練"],
    ["**Fine-tune**", "model.pt", "÷ 20", "fine-tune"],
    ["Fine-tune w/o Δt scaling", "model.pt", "原始秒數", "fine-tune"],
    ["Scratch", "隨機初始化", "原始秒數", "從頭訓練"],
], [3.0, 2.1, 1.9, 2.32], row_h=0.36, lines=[
    "訓練資料：10 月 9,449 趟（HW1 的 280 趟 tuning／test 不參與）",
    "三組訓練設定相同，以 tuning trips 的 MAE 選最佳 checkpoint；每組 3 個 seed（超參數見附錄）",
], note="學習率與訓練長度的比較見附錄：Fine-tune 需要較大的學習率與較長的訓練，才會超過 Scratch。")

# ================================================================ 04 setup
section("04　Experimental Setup & Baselines")
if FULL:
    table_slide("Data Splits", [
        ["", "Random-trip split", "Date split", "Cross-city"],
        ["Test", "10 月 224 趟（HW1 的 test）", "12/01 500 趟", "台北 12/04 500 趟"],
        ["和訓練資料的關係", "同 4 天；74.6% 有同路線、同方向、同時段的訓練趟", "不同日期", "不同城市、不同路線"],
        ["模型", "同一組模型（10 月訓練、HW1 的 56 趟 tuning）", "同左", "同左；另做台北 fine-tune"],
    ], [1.9, 2.9, 2.0, 2.52], row_h=[0.36, 0.42, 0.62, 0.62], lines=[
        "**Date split 為主要結果**：Random-trip split 的 test 和訓練資料重疊，對學習型模型偏樂觀",
        "台北依路線分組（208／208區／208直 為一組）切分：test／tune／train 約 20／10／70%",
    ], note="HW1 的切法每天抽 70 趟當 tuning／test，其餘全部訓練。三個 test 用同一組模型評估，差別只在 test 資料。"
            "台北的 fine-tune 實驗另外用台北 train 路線的資料（11,567 趟）。")
s = bullets("Baselines & Metrics", [
    "**不用路網**：Linear、Cubic spline" + ("、Kalman + RTS（σ_{a} = 0.1 m/s²）" if FULL else ""),
    "**用路網**：HMM 地圖匹配＋沿最短路徑內插（HW1；σ_{z} = 5.51 m、β = 50 m，HW1 調參集決定）",
    "**指標**：被遮點的 MAE、RMSE（公尺），和論文的 recovery 評估相同",
], body_box=(L, TOP, W, 2.0), note="Baseline 都是 HW1 的程式與參數，直接套到新的 test 趟次（eval_baselines.py）；在 HW1 test 上重算和 HW1 報告的數字相同（HMM 差 ≤ 0.1 m）。"
        + ("誤差拆成 along-track／cross-track 的結果放在附錄。" if FULL else ""))
formula(s, HW1_FORM / "f_metrics.png", L + 0.2, 3.5, scale=0.7)

# ================================================================ 05 results
section("05　Results & Analysis")
if FULL:
    table_slide("Main Results：Date Split（12/01，500 趟）", [
        ["方法", "MAE（m）", "", "", "RMSE（m）", "", ""],
        ["", "k = 2", "k = 4", "k = 8", "k = 2", "k = 4", "k = 8"],
        ["HMM（路網）", "**107.4**", "**154.1**", "260.6", "144.7", "202.1", "344.8"],
        ["**Fine-tune**", "117.2", "167.1", "**259.1**", "**140.9**", "**201.5**", "**318.4**"],
        ["Fine-tune w/o Δt scaling", "117.8", "171.4", "279.3", "141.8", "208.1", "343.3"],
        ["Scratch", "118.3", "171.8", "277.4", "142.5", "208.5", "340.8"],
        ["Linear", "121.0", "180.8", "303.6", "146.2", "219.8", "374.6"],
        ["Kalman + RTS", "124.1", "178.9", "299.0", "147.6", "214.5", "367.3"],
        ["Zero-shot", "129.4", "190.7", "308.0", "153.9", "230.9", "379.0"],
    ], [2.6, 1.12, 1.12, 1.12, 1.12, 1.12, 1.12], row_h=0.33, header_rows=2, lines=[
        "k = 2、4：HMM 最好；k = 8：Fine-tune 和 HMM 相當（差 1.5 m）",
        "RMSE 三個 k 都是 Fine-tune 最低 → 大誤差較少",
    ], note="模型的數字是 3 個 seed 的平均；seed 間的標準差在 MAE 都 ≤ 2.6 m（Fine-tune k=8：±2.3）。公尺，粗體為各欄最佳。k = 8 的 P90：Fine-tune 503 m、HMM 556 m。")
else:
    table_slide("Main Results（12/01，500 趟）", [
        ["方法", "MAE（m）", "", "", "", "RMSE（m）", "", "", ""],
        ["", "k = 2", "k = 4", "k = 8", "Random\n50%", "k = 2", "k = 4", "k = 8", "Random\n50%"],
        ["HMM（路網）", "**107.4**", "**154.1**", "260.6", "**157.5**", "144.7", "202.1", "344.8", "**219.9**"],
        ["Linear", "121.0", "180.8", "303.6", "183.6", "146.2", "219.8", "374.6", "235.8"],
        ["Cubic spline", "122.5", "179.0", "302.5", "191.7", "146.0", "214.8", "372.4", "243.8"],
        ["Zero-shot", "129.4", "190.7", "308.0", "186.5", "153.9", "230.9", "379.0", "236.2"],
        ["**Fine-tune**", "117.2", "167.1", "**259.1**", "174.8", "**140.9**", "**201.5**", "**318.4**", "221.1"],
        ["Fine-tune w/o Δt scaling", "117.8", "171.4", "279.3", "180.8", "141.8", "208.1", "343.3", "234.8"],
        ["Scratch", "118.3", "171.8", "277.4", "181.9", "142.5", "208.5", "340.8", "232.4"],
    ], [2.28] + [0.88] * 8, row_h=[0.3, 0.45] + [0.28] * 7, header_rows=2, font_size=12, focus={2, 6}, breaks=(5,),
        lines=[
        "k = 2、4 與 Random 50%：**HMM 最好**；k = 8：Fine-tune 和 HMM 相當",
        "RMSE 在 k = 2、4、8 都是 **Fine-tune 最低** → 大誤差較少",
    ], note="模型的數字是 3 個 seed 的平均；seed 間的標準差在 MAE 都 ≤ 2.6 m（Fine-tune k=8：±2.3）。公尺，粗體為各欄最佳。k = 8：Fine-tune 比 HMM 少 1.5 m；P90 為 Fine-tune 503 m、HMM 556 m。"
            "Random 50%：只評估、不重新訓練（模型只用 regular masking 訓練過）；第一點與最後一點保留，中間隨機遮 n // 2 點，以 trip id 為 seed，所有方法同一組遮罩。"
            "遮點數和 k = 2 相近，但常連續遮掉多點：MAE 比 k = 2 高 50–64 m（Cubic spline 69 m）。"
            "上半是 baseline，下半是 UniTraj 的四種設定（順序同 Training Setup）。"
            "HW1 的 test（10 月 224 趟）排序相同：HMM 158.6、Fine-tune 173.6、不縮放 178.6、Scratch 181.0、Linear 183.3、Zero-shot 186.8。")
fig_caption("MAE Gap to HMM", F("res_dates_delta"), [
    "不用路網的方法中 Fine-tune 都最好；k 越大，差距越大",
    *([] if FULL else ["**w/o Δt scaling ≈ Scratch**：pre-trained weights 要配合 Δt scaling 才有幫助"]),
    "Zero-shot 比 Linear 還差：pre-trained weights 需要 fine-tune",
], img_h=2.6 if FULL else 2.45, note="縱軸是各方法的 MAE 減去 HMM 的 MAE，負值代表比 HMM 好。error bar 是 3 個 seed 的標準差。"
                   + ("" if FULL else "k = 8：Fine-tune 259.1 ± 2.3、w/o Δt scaling 279.3 ± 1.4、Scratch 277.4 ± 2.6（3 seeds），Fine-tune 少 18–20 m，遠大於 seed 間的標準差；"
                                      "tuning MAE 也一樣（177.2、183.6、183.8）。k = 2 只差 0.5–1 m：點夠密時差異很小。"
                                      "更正 HW2 論文報告第 32 頁「zero-shot 是 linear 的 3 倍（649 vs 206 m）」：當時抽的 500 趟中有 85 趟是研究範圍外的長途快線（跨度 35–58 km），"
                                      "zero-shot 在這些趟 MAE 2.2 km；範圍內 415 趟 zero-shot 190.9、linear 187.6 m，兩者相當，和這頁一致。"))
if FULL:
    table_slide("Pre-training 與 Δt Scaling", [
        ["", "Tuning MAE（10 月 56 趟）", "Test k=8（Random-trip）", "Test k=8（Date）"],
        ["**Fine-tune**", "**177.2 ± 1.5**", "**254.8 ± 4.0**", "**259.1 ± 2.3**"],
        ["Fine-tune w/o Δt scaling", "183.6 ± 0.9", "280.7 ± 2.3", "279.3 ± 1.4"],
        ["Scratch", "183.8 ± 0.9", "276.8 ± 1.8", "277.4 ± 2.6"],
    ], [2.6, 2.24, 2.24, 2.24], row_h=0.38, lines=[
        "Fine-tune 在三個 seed、兩個 test 都最好：k = 8 少 18–26 m，遠大於 seed 間的標準差",
        "不縮放的 pre-training 和從頭訓練幾乎相同 → **pre-trained weights 要配合 Δt scaling 才有幫助**",
        "k = 2 只差 0.5–1 m：點夠密時差異很小",
    ], note="平均 ± 樣本標準差，3 個 seed（0、1、2）。k = 4 的差距是 4–5 m。")
fig_caption("Reconstruction Example 1（k = 8）", F("res_example1"), [
    "HMM 在保留點之間選了另一條最短路徑；Fine-tune 沿著實際路線",
], img_h=3.25, note="12/01 test 的一趟（69 點）。選法：40–70 點、兩種方法的 MAE 都在前 90% 內的趟次中，Fine-tune 贏 HMM 最多的一趟。"
                   "Fine-tune 是 seed 0。")
fig_caption("Reconstruction Example 2（k = 8）", F("res_example2"), [
    "HMM 貼著道路；Fine-tune 的點偏離道路，轉彎處被拉直",
], img_h=3.25, note="12/01 test 的一趟（54 點），同樣的選法下 HMM 贏 Fine-tune 最多的一趟。Fine-tune 是 seed 0。")
table_slide("Complementarity of HMM and Fine-tune", [
    ["MAE（m）", "k = 2", "k = 4", "k = 8"],
    ["HMM", "107.4", "154.1", "260.6"],
    ["Fine-tune", "117.2", "167.1", "259.1"],
    ["Average of HMM and Fine-tune", "**107.8**", "**153.0**", "**245.6**"],
], [3.32, 2.0, 2.0, 2.0], row_h=0.38, lines=[
    "直接平均兩者的還原點，k = 8 比兩者都少約 14 m；k = 2、4 和 HMM 相當",
    "兩者的錯誤不完全重疊：k = 2、4、8 分別有 42%、42%、47% 的點 Fine-tune 比 HMM 近",
], note="MAE（m）。簡單平均、沒有調權重；Fine-tune 3 個 seed 各自和 HMM 平均後再取平均（seed 間標準差 ≤ 1.4 m）。"
        + ("附錄的誤差拆解：" if FULL else "誤差拆成沿行進方向與垂直方向：")
        + "HMM 的 cross-track（偏離道路）較小，Fine-tune 的 along-track（時間方向）較小。")
if FULL:
    fig_caption("Effect of the Split", F("res_split_ci"), [
        "k = 8：Random-trip split 時 Fine-tune 比 HMM 少 12.0 m；Date split 只少 1.5 m，95% 區間跨 0",
        "k = 2、4 兩種切法都是 HMM 較好；HMM 不需訓練，不受切法影響",
    ], img_h=2.45, note="以趟為單位 bootstrap 4,000 次的 95% 區間，只反映 test 抽樣的不確定性，不含 seed 變異。"
                       "單一 seed（seed 0）時 k = 8 的差距是 16.5 m 與 4.0 m，seed 0 剛好是三個 seed 中最好的。")
if FULL:
    fig_caption("Random Masking 50%", F("res_r50"), [
        "遮點數和 k = 2 相近，但常連續遮掉多點：MAE 增加 50–64 m",
        "排序不變，HMM 增加最少；模型只用 regular masking 訓練過",
    ], img_h=2.5, note="只評估、不重新訓練。第一點與最後一點保留，中間隨機遮 n // 2 點，以 trip id 為 seed，所有方法同一組遮罩。"
                       "模型為 3 個 seed 的平均。RMSE：HMM 219.9、Fine-tune 221.1（Date split）。"
                       "Random-trip split（HW1 test）結果相同：HMM 158.6、Fine-tune 173.6、不縮放 178.6、Scratch 181.0、Linear 183.3、Zero-shot 186.8。")
table_slide("Cross-city：Taipei（Direct Transfer）", [
    ["台北 test 500 趟", "MAE k=2", "MAE k=4", "MAE k=8", "RMSE k=2", "RMSE k=8"],
    ["HMM（台北路網、HW1 參數）", "**88.8**", "**126.3**", "**198.5**", "**113.6**", "**268.8**"],
    ["Linear", "99.5", "151.5", "254.2", "120.7", "320.3"],
    ["Zero-shot", "111.3", "163.2", "262.8", "133.0", "329.0"],
    ["Fine-tune w/o Δt scaling（高雄）", "119.3", "168.1", "267.5", "250.1", "391.8"],
    ["Scratch（高雄）", "121.5", "173.1", "282.4", "274.0", "442.0"],
    ["Fine-tune（高雄）", "127.6", "178.0", "292.3", "303.0", "449.4"],
], [3.12, 1.24, 1.24, 1.24, 1.24, 1.24], row_h=0.3, lines=[
    "高雄訓練的模型**比 Linear 還差**；HMM 只需要路網，換城市仍最好",
    "範圍 17–20 km 的 9 趟模型完全失效（高雄訓練資料 > 15 km 只有 0.7%）；排除後仍比 Linear 差",
], note="台北 12/04 的 500 趟，路線（75 條）不在任何訓練資料。模型是 3 個 seed 的平均。"
        "台北公車較慢：相鄰兩點距離中位數 195 m（高雄 222 m）；Linear 在台北的 MAE 也比高雄低。"
        + ("加入台北資料再訓練的結果見下一頁。" if FULL else
           "台北路線依路線分組（208／208區／208直 為一組）切分，test 的 500 趟取自約 20% 的路線組。")
        + "台北的 within-30 m-of-route 需要 TDX 路線線形，等 TDX 金鑰更新後補。")
if FULL:
    table_slide("Cross-city：Taipei（台北資料再訓練）", [
        ["起點", "台北訓練 500 趟", "", "", "台北訓練 11,567 趟", "", ""],
        ["", "k = 2", "k = 4", "k = 8", "k = 2", "k = 4", "k = 8"],
        ["model.pt（Δt ÷ 20）", "**99.0**", "**146.8**", "**244.7**", "104.7", "153.3", "251.6"],
        ["高雄的 Fine-tune", "102.6", "149.6", "250.0", "110.9", "155.4", "253.6"],
        ["從頭訓練", "134.9", "181.9", "274.8", "**99.5**", "**147.4**", "**245.9**"],
    ], [2.6, 1.12, 1.12, 1.12, 1.12, 1.12, 1.12], row_h=0.34, header_rows=2, lines=[
        "對照（k = 8）：HMM **198.5**、Kalman 248.5、Linear 254.2；直接套用 292.3",
        "最好約 245 m：比 Linear 少 9 m，和 Kalman 相當；**HMM 領先 46 m**",
        "**資料少時 pre-training 效果大**：500 趟少 30 m，從頭不穩定（3 seeds）",
        "從高雄的 Fine-tune 開始沒有比 model.pt 好",
    ], note="MAE（m），台北 test 500 趟。500 趟的 model.pt 起點與從頭訓練是 3 個 seed 的平均 ± 標準差"
            "（500 趟子集固定，seed 只影響初始化、batch 順序與遮罩）；其餘每組 1 個 seed。"
            "從頭訓練各 seed 的 k = 8：268.2、274.1、282.0；seed 2 的 k = 2 是 167.6，三個 k 都比 Linear 差。"
            "標準差（k = 2／4／8）：model.pt 起點 0.1／0.1／0.1（學習率 3×10⁻⁵，三個 seed 幾乎相同）、從頭訓練 28.3／21.6／6.9。11,567 趟時兩者相當（1 seed）。訓練資料是台北 train 路線（217 組、257 條）的趟次；tuning 用台北 tune 路線的 100 趟。"
            "全部資料：學習率 1×10⁻³、150 epochs；500 趟沿用高雄 500 趟調出的設定（model.pt 與高雄起點 3×10⁻⁵、從頭 3×10⁻⁴），60 epochs × 181 batches。"
            "學習率 1×10⁻³ 時，model.pt 起點在長趟（離起點 > 15 km 的 24 趟）較差：k = 8 401 m，500 趟版本 310 m；其餘 476 趟三個最好的模型都約 240 m。"
            "沿路方向誤差（k = 8）：台北訓練的模型 171 m、Linear 171 m、HMM 164 m。")

if FULL:
    table_slide("Sampling Rate：30 s 資料", [
        ["12/01 原生 30 s，497 趟", "MAE（m）", "", "", "RMSE（m）", "", ""],
        ["", "k = 2", "k = 4", "k = 8", "k = 2", "k = 4", "k = 8"],
        ["HMM（路網）", "**52.4**", "**91.6**", "**142.0**", "71.6", "**120.2**", "**189.6**"],
        ["Linear", "56.0", "103.2", "165.6", "70.3", "126.1", "205.6"],
        ["Zero-shot", "83.9", "126.0", "185.9", "103.1", "155.1", "229.1"],
        ["Fine-tune（60 s）", "149.6", "176.1", "223.4", "232.2", "254.2", "295.5"],
        ["Fine-tune（60＋30 s）", "57.0", "101.5", "156.1", "**69.9**", "123.9", "192.7"],
    ], [2.6, 1.12, 1.12, 1.12, 1.12, 1.12, 1.12], row_h=0.32, header_rows=2, lines=[
        "**Fine-tune（60 s）**：只用 60 s 資料訓練，在 30 s 上**比 Linear 還差**",
        "**Fine-tune（60＋30 s）**：加入 11/30 的 30 s 資料、依缺口分鐘數遮點；在 60 s 上的表現不變",
        "HMM 不需重新訓練；和台北相同，**模型要用相同取樣條件的資料訓練**",
    ], note="12/01 test 的 500 趟（60 s 模擬）對到原生資料（約 30 s 一點）的同一台車、同一時段，對不上的 3 趟排除；60 s 的點 99% 是原生點的子集。"
            "同樣的 k，30 s 的缺口只有 60 s 的一半，所有方法的 MAE 約降 45–55%（HMM 107.6 → 52.4 m）；同樣 8 分鐘的缺口（30 s 的 k = 16）HMM 248.7、Fine-tune（加入 30 s）253.1、Linear 288.5，和 60 s 的 k = 8 接近。"
            "加入 30 s 訓練：10 月 60 s＋11/30 原生 30 s，每個 batch 只有一種取樣率，60 s 遮 k ∈ {2, 4, 8}、30 s 遮 k ∈ {2, 4, 8, 16}，兩者都練到 1–8 分鐘的缺口；3 個 seed，標準差 ≤ 1.3 m。"
            "Fine-tune（60 s）也比同樣 Δt ÷ 20、沒有 fine-tune 的 Zero-shot 差。"
            "只用 60 s 訓練的 Fine-tune 3 個 seed 差異很大（標準差 17–24 m）；w/o Δt scaling、Scratch 在 30 s 上 k = 2 為 266.8、246.1 m。"
            "粗體為表中最佳；spline、Kalman 在 k = 2 的 RMSE 為 66.3、69.1 m。"
            "60 s 的 Date split（500 趟）：加入 30 s 訓練 117.3／167.0／258.5，只用 60 s 訓練 117.2／167.1／259.1（3 seeds 平均）。")
table_slide("Inference Time", [
    ["方法", "執行方式", "每趟、每個 k（ms）"],
    ["UniTraj", "GPU，每批 256 趟", "**0.25**"],
    ["UniTraj", "GPU，一次一趟", "9.4"],
    ["UniTraj", "CPU 單核，每批 256 趟", "15.2"],
    ["HMM（路網）", "CPU 單核", "170"],
    *([["Kalman + RTS", "CPU 單核", "1.7"]] if FULL else []),
    ["Cubic spline", "CPU 單核", "0.85"],
    ["Linear", "CPU 單核", "0.59"],
], [2.6, 3.72, 3.0], row_h=0.34, lines=[
    "同樣用單核 CPU，UniTraj 比 HMM 快約 **11 倍**；GPU 批次處理快約 **700 倍**",
    "HMM 不需訓練，但要載入路網（5.4 s）；UniTraj 要先訓練（約 20–30 分鐘 GPU），換城市" + ("或取樣率" if FULL else "") + "要重新訓練",
], note="RTX 5070、Ryzen 7 7700。12/01 的 497 趟（60 s），每趟在 k = 2、4、8 各還原一次算一個單位。"
        "UniTraj 不含載入模型，先暖機、取 3 次最快；含建立輸入（padding、遮罩）。CPU 8 threads 時 4.6 ms。"
        "HMM、" + ("Kalman、" if FULL else "") + "Cubic spline、Linear 是 HW1 的程式，單一 process，在前 100 趟上量；評估時 HMM 用 8 個 process 平行。"
        "12/16 加入 spline 後整張表重量一次（runs/eval_dense60/inference_time.csv；前一次 0.27／10.5／14.8／171 ms，倍數約 12 與 600 倍）。"
        "訓練時間：150 epochs、單獨執行時約 20–27 分鐘。程式：finetune/time_inference.py。")

# ================================================================ 06 discussion
section("06　Discussion & Conclusion")
if FULL:
    bullets("Discussion", [
        "**Pre-training 在資料少時幫助較大**：500 趟時比 Scratch 少 10 m（高雄）、30 m（台北）；資料多時差距縮小",
        "**Zero-shot 的更正**：「linear 的 3 倍」來自範圍外的長途快線；範圍內兩者相當（190.9 vs 187.6 m）",
        "**遮點要依缺口時間**：加入 30 s 資料時若依點數遮點，同樣的 k 缺口只有一半，k = 8 變差（270.5 m）",
    ], note="Pre-training：高雄是同樣訓練量下的 tuning MAE（500 趟少 10 m、9,449 趟少 3 m，附錄）；台北是 test k = 8（500 趟少 30 m，3 seeds；11,567 趟時相當，1 seed）。"
            "Zero-shot：論文報告的 500 趟中有 85 趟是研究範圍外的長途快線（跨度 35–58 km），zero-shot 在這些趟 MAE 2.2 km。"
            "座標以約 5 km 的標準差正規化，跨度 50 km 的趟次超出 pre-training 的範圍（推論）。"
            "11/30 那組 k 相同時時間缺口只有 10 月的一半。"
            "沿路（along-track）誤差：高雄 12/01 Fine-tune 比 HMM 小（179 vs 191 m）；台北路線沒看過，和 Linear 相同（171 m）。"
            "這個解讀是推測：時間上的優勢可能來自看過同一條路線；台北同時換了城市，兩個因素無法分開。"
            "依點數遮點那組只有一個 seed；改成依缺口分鐘數遮點（3 seeds）後 k = 8 為 258.5 m，和只用 10 月（259.1）相同，見 Sampling Rate 那頁與附錄。")
if FULL:
    bullets("Limitations", [
        "Date split 只有一天 test（12/01）；台北也只有一天",
        "60 秒資料由較密的輪詢模擬，不是原生的 60 秒回報",
        "高雄每組 3 個 seed；台北只有 500 趟的兩組有 3 個，其餘 1 個；HMM 參數沿用 HW1",
        "答案本身是 GPS（σ_{z} ≈ 5.5 m）",
    ])
bullets("Conclusion", [
    "**Fine-tune（Δt scaling）** 在三個 k 都勝過 Scratch、Zero-shot 與不用路網的 baseline",
    "**Δt scaling 是 pre-training 有效的關鍵**：不縮放時和從頭訓練相同",
    "和 HMM 比：點密時 HMM 較好；k = 8 相當且 RMSE 較低；兩者平均最好",
    *(["**切法影響結論**：同一天的切法高估學習型模型（k = 8：12.0 → 1.5 m）",
       "**換城市或取樣率**：HMM 不需重新訓練；模型要用相同條件的資料再訓練（台北再訓練後和 Kalman 相當）"] if FULL else
      ["**換城市**：HMM 只需換路網、仍最好；高雄訓練的模型直接套用到台北比 Linear 還差",
       "**推論速度**：UniTraj 單核 CPU 比 HMM 快約 11 倍，GPU 批次快約 700 倍"]),
    "未來：讓模型使用路網（如 road-aware decoding）、多城市資料",
], note="" if FULL else "限制：test 各只有一天（高雄 12/01、台北 12/04）；60 秒資料由較密的輪詢模擬，不是原生的 60 秒回報；"
        "高雄每組 3 個 seed；HMM 參數沿用 HW1；答案本身是 GPS（σz ≈ 5.5 m）。")

# ================================================================ appendix
section("Appendix")
table_slide("Appendix：Training Hyperparameters", [
    ["項目", "設定"],
    ["Optimizer", "AdamW，weight decay 0.01"],
    ["Learning rate", "$1e-3$，warm-up 1 epoch 後 cosine decay"],
    ["Batch size", "64"],
    ["Epochs", "150，不提早停止"],
    ["Gradient clipping", "1.0"],
    ["Checkpoint", "tuning trips 的 MAE（k = 2、4、8 平均）最低的 epoch"],
    ["Seeds", "0、1、2"],
    *([["台北 500 趟", "model.pt 起點 $3e-5$、從頭訓練 $3e-4$；60 epochs × 181 batches"]] if FULL else []),
], [2.6, 6.72], row_h=0.36, note="Fine-tune、Fine-tune w/o Δt scaling、Scratch 三組用同一套設定（下一頁的比較後選定）。")
table_slide("Appendix：Learning Rate & Training Length", [
    ["Tuning MAE（m）", "lr $3e-5$", "lr $3e-4$", "lr $1e-3$"],
    ["Fine-tune", "188.8", "183.1", "**175.5**"],
    ["Fine-tune w/o Δt scaling", "—", "189.7", "184.4"],
    ["Scratch", "253.4（60 epochs）", "188.0", "184.6"],
], [3.32, 2.0, 2.0, 2.0], row_h=0.38, lines=[
    "全部 150 epochs、不提早停止，取 tuning 最好的 epoch（seed 0）",
    "原本用 early stopping 以「訓練前」為基準：Fine-tune 在大學習率下前幾個 epoch 必然先變差，被提前停止，不公平",
    "Fine-tune 在學習率 $1e-3$ 時第 15 epoch 一度惡化到 248.9 m，學習率下降後恢復並超過所有組",
])
fig_caption("Appendix：Training Curves", F("res_tune_curves"), [
    "學習率 $1e-3$、seed 0；前幾個 epoch 的誤差達數公里（左，對數縱軸），右為後段放大",
], img_h=3.0)
fig_caption("Appendix：Training Data Size", F("data_size_curve"), [
    "同樣訓練量（60 epochs × 148 batches），每格取 tuning 最好的學習率；差距 10.1 → 5.6 → 3.5 → 3.0 m",
], img_h=3.0, note="資料少時大學習率會破壞 pre-trained weights：500 趟時 3×10⁻⁴、1×10⁻³ 都沒超過訓練前。")
if FULL:
    table_slide("Appendix：加入 11/30 原生取樣的資料", [
        ["12/01 test MAE（m）", "訓練資料（遮點）", "k = 2", "k = 4", "k = 8"],
        ["Fine-tune（$1e-3$）", "10 月", "117.6", "167.0", "256.6"],
        ["Fine-tune（$1e-3$）", "10 月＋11/30（依點數）", "**116.9**", "171.5", "270.5"],
        ["Fine-tune（$1e-3$）", "10 月＋11/30（依缺口）", "117.2", "**166.7**", "**256.6**"],
        ["Fine-tune（$3e-4$）", "10 月＋11/30（依點數）", "**116.9**", "169.8", "274.1"],
        ["Fine-tune w/o Δt scaling", "10 月＋11/30（依點數）", "117.8", "170.7", "277.4"],
        ["Scratch", "10 月＋11/30（依點數）", "150.3", "220.7", "303.9"],
    ], [2.5, 2.62, 1.4, 1.4, 1.4], row_h=0.34, lines=[
        "11/30 約 30 秒一點（3,187 趟）：依點數遮點時 k = 4、8 變差；依缺口分鐘數遮點則和只用 10 月相同",
        "seed 0；tuning 用 11/30 的 100 趟（60 秒模擬；依缺口那組另加同一批趟次的 30 s 版本）",
    ], note="依點數：每個 batch 抽 k ∈ {2, 4, 8}，30 s 資料的缺口只有 60 s 的一半。依缺口：每個 batch 只有一種取樣率，60 s 遮 k ∈ {2, 4, 8}、30 s 遮 k ∈ {2, 4, 8, 16}，"
            "兩者都練到 1–8 分鐘的缺口（train.py --gap-mask）；3 seeds 平均 117.3／167.0／258.5。依點數那組的 Scratch 失敗（比 Linear 差）。")
if FULL:
    table_slide("Appendix：Error Decomposition（Date Split）", [
        ["方法", "along k=2", "along k=4", "along k=8", "cross k=2", "cross k=4", "cross k=8"],
        ["HMM（路網）", "96.0", "126.0", "191.4", "**26.3**", "**54.8**", "**124.6**"],
        ["**Fine-tune**", "**95.5**", "**123.6**", "**179.0**", "44.3", "83.8", "147.2"],
        ["Linear", "98.5", "128.7", "196.4", "42.7", "96.0", "188.4"],
    ], [2.0, 1.22, 1.22, 1.22, 1.22, 1.22, 1.22], row_h=0.36, lines=[
        "Fine-tune 的 **along-track** 誤差最低（k = 8 比 HMM 少 12 m）：時間方向估得較準",
        "HMM 的 **cross-track** 誤差最低：路網把點拉回道路；還原點在道路 15 m 內的比例 HMM 99%、Fine-tune 40–55%",
        "UniTraj 推論時不用路網（論文 §4）：偏離道路是可預期的弱點",
    ], note="along：沿真實行進方向的誤差；cross：垂直方向的誤差（HW1 的拆法）。官方路線 30 m 內（k = 8）：HMM 65.0%、Fine-tune 20.8%、Linear 17.3%。")
if FULL:
    table_slide("Appendix：Random-trip Split（224 趟）", [
        ["方法", "MAE（m）", "", "", "RMSE（m）", "", ""],
        ["", "k = 2", "k = 4", "k = 8", "k = 2", "k = 4", "k = 8"],
        ["HMM（路網）", "**108.0**", "**157.2**", "266.7", "146.2", "206.6", "351.5"],
        ["**Fine-tune**", "116.9", "166.3", "**254.8**", "**140.8**", "**200.0**", "**313.7**"],
        ["Fine-tune w/o Δt scaling", "117.4", "171.3", "280.7", "141.6", "207.1", "345.1"],
        ["Scratch", "117.7", "171.2", "276.8", "142.0", "206.9", "340.3"],
        ["Linear", "121.4", "182.8", "308.5", "146.2", "220.1", "379.2"],
        ["Zero-shot", "131.1", "192.9", "315.6", "156.2", "233.1", "387.4"],
    ], [2.6, 1.12, 1.12, 1.12, 1.12, 1.12, 1.12], row_h=0.32, header_rows=2, lines=[
        "HW1 的 test；模型為 3 個 seed 的平均；Fine-tune 的 seed 標準差 0.6／1.2／4.0 m",
    ])
if FULL:
    table_slide("Appendix：各 Seed 的 k = 8 MAE", [
        ["", "Random-trip split", "", "", "Date split", "", ""],
        ["", "seed 0", "seed 1", "seed 2", "seed 0", "seed 1", "seed 2"],
        ["Fine-tune", "250.2", "256.9", "257.2", "256.6", "261.3", "259.4"],
        ["Fine-tune w/o Δt scaling", "282.6", "278.2", "281.3", "280.4", "277.7", "279.9"],
        ["Scratch", "278.4", "277.0", "274.9", "278.6", "279.1", "274.4"],
        ["HMM", "266.7", "", "", "260.6", "", ""],
    ], [2.6, 1.12, 1.12, 1.12, 1.12, 1.12, 1.12], row_h=0.36, header_rows=2, lines=[
        "seed 0 是 Fine-tune 三個 seed 中最好的；Date split 有一個 seed（261.3）比 HMM 差",
    ])
bullets("References", [
    "[1] Y. Zhu et al. UniTraj: Learning a universal trajectory foundation model from billion-scale worldwide traces. NeurIPS, 2025.",
    "[2] P. Newson and J. Krumm. Hidden Markov map matching through noise and sparseness. ACM SIGSPATIAL GIS, 2009.",
    "[3] J. Su et al. RoFormer: Enhanced transformer with rotary position embedding. Neurocomputing, 2024.",
    *(["[4] H. E. Rauch, F. Tung, and C. T. Striebel. Maximum likelihood estimates of linear dynamic systems. AIAA J., 1965.",
       "[5] G. Boeing. OSMnx. Computers, Environment and Urban Systems, 2017.",
       "[6] 交通部 TDX 運輸資料流通服務平臺；OpenStreetMap contributors（ODbL）"] if FULL else
      ["[4] 交通部 TDX 運輸資料流通服務平臺；OpenStreetMap contributors（ODbL）"]),
])

for n, slide in enumerate(prs.slides, 1):
    if n > 1:  # no number on the cover
        add_slide_number(slide, n)
    equations(slide)
prs.save(OUT)
print("slides:", len(prs.slides), "->", OUT)
