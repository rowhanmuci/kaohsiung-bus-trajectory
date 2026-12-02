"""Build the UniTraj paper-presentation deck (Paper_Presentation.pptx) on the HW1 Google Slides template.

Structure follows the course's suggested outline (115_1_STD_Final_Presentation.pdf p.3): title / source / presenter,
introduction & motivation, problem definition, data processing & representation, methodology & model design,
results & analysis, discussion & critical reflection, application to the HW1 dataset. Each slide carries
speaker notes (kept by Google Slides on upload); they hold the derivations and details that are not on the slides.

Inputs:
  ../../HW2/1_main_UniTraj_NeurIPS2025.pdf   the paper; its figures and tables (with captions) are cropped into figures/
  refs/roformer.pdf                          RoFormer (arXiv 2104.09864), the RoPE paper UniTraj cites
  figures/own_*.png                          our figures (python make_figures.py)
Formulas are rendered with matplotlib mathtext into formulas/.
Slide text markup: **bold**, [text](url) hyperlink, _{sub}, ^{sup}.

Run: python make_figures.py && python build_pptx.py [out.pptx]
"""
import json
import re
import subprocess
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
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Inches  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PAPER = ROOT / "HW2" / "1_main_UniTraj_NeurIPS2025.pdf"
ROFORMER = HERE / "refs" / "roformer.pdf"  # arXiv 2104.09864, the RoPE paper UniTraj cites
TEMPLATE = ROOT / "HW1" / "report" / "template.pptx"
FIG, FORM = HERE / "figures", HERE / "formulas"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "Paper_Presentation.pptx"
_me = ROOT / "personal.json"  # presenter's name and student ID; kept out of git
ME = json.loads(_me.read_text(encoding="utf-8")) if _me.exists() else {"name": "（姓名）", "student_id": "（學號）"}
PRESENTER = f"{ME['name']}　{ME['student_id']}"
TEAL, ROW_ALT, WHITE = RGBColor(0x4D, 0xB6, 0xAC), RGBColor(0xF3, 0xF3, 0xF3), RGBColor(0xFF, 0xFF, 0xFF)
L, W, TOP, BOTTOM = 0.34, 9.32, 1.38, 5.05  # content box (inches)
SLDNUM = ('<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
          'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
          '<p:nvSpPr><p:cNvPr id="{id}" name="Slide Number {id}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
          '<p:nvPr><p:ph type="sldNum" idx="12"/></p:nvPr></p:nvSpPr><p:spPr/>'
          '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="r"/>'
          '<a:fld id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum"><a:rPr lang="zh-TW"/><a:t>{n}</a:t></a:fld>'
          '<a:endParaRPr lang="zh-TW"/></a:p></p:txBody></p:sp>')

CROP_DPI = 600  # paper figures are rendered at this resolution before cropping
# figures and tables with their captions: (pdf, page, crop box in pixels at 300 dpi; scaled to CROP_DPI)
PAPER_FIGURES = {
    "paper_fig1_overview": (PAPER, 2, (435, 285, 2109, 1010)),
    "paper_fig2_classification": (PAPER, 8, (1265, 1610, 2105, 2100)),
    "paper_table2_recovery": (PAPER, 7, (444, 315, 2115, 870)),
    "paper_table3_prediction": (PAPER, 8, (1200, 780, 2112, 1365)),
    "paper_table4_ablation": (PAPER, 9, (450, 310, 2090, 612)),
    "paper_fig3_study": (PAPER, 9, (450, 990, 2090, 1412)),
    "paper_fig4_worldtrace": (PAPER, 15, (510, 540, 2040, 1111)),
    "paper_fig6_resampling": (PAPER, 20, (451, 294, 2095, 1377)),
    "paper_fig7_masking": (PAPER, 22, (600, 288, 1944, 759)),
    "paper_fig8_architecture": (PAPER, 24, (520, 1935, 2030, 2764)),
    "paper_fig9_generation": (PAPER, 29, (440, 1543, 2109, 2875)),
    "paper_eq42_rope": (PAPER, 25, (906, 1446, 1615, 1591)),  # Eq. 42 only (number and trailing comma left out)
    # the theta_i definition set inside the text below Eq. 42; the bottom edge stops right above the next text line
    # (1726.5 x 2 = row 3453 at 600 dpi), whose ascenders sit just under the fraction
    "paper_theta_rope": (PAPER, 25, (1845, 1670, 2095, 1726.5)),
    "roformer_fig1_rope": (ROFORMER, 5, (585, 1680, 1965, 2543)),
    "roformer_fig2_decay": (ROFORMER, 8, (570, 285, 1980, 1104)),
}
FORMULAS = {
    "f_traj": r"$\tau=\{p_1,p_2,\ldots,p_n\},\quad p_i=(\mathrm{lng}_i,\ \mathrm{lat}_i,\ t_i),\quad \Delta t_i=t_i-t_{i-1}$",
    "f_goal": r"$F:\ \tau\ \mapsto\ h\in\mathbb{R}^{d}$",
    "f_norm": r"$(x_i,\ y_i)=(\mathrm{lng}_i-\mathrm{lng}_1,\ \mathrm{lat}_i-\mathrm{lat}_1)$",
    "f_embed": r"$h_i=\mathrm{Conv1D}([x_i,\ y_i])\ +\ (W_t\,\Delta t_i+b_t)$",
    "f_R": r"$R(n)=1-(1-R_{\min})\,\frac{\ln(n-n_{\min}+1)}{\ln(n_{\max}-n_{\min}+1)},\quad n_{\min}<n<n_{\max}$",
    "f_loss": r"$\mathcal{L}=\frac{1}{|I|}\sum_{j\in I}\|(\hat{x}_j,\hat{y}_j)-(x_j,y_j)\|_2^{2}$",
    "f_rope_rel": r"$q_m^{\top}k_n=x_m^{\top}W_q^{\top}\,R^{d}_{\Theta,n-m}\,W_k\,x_n$",
    "f_attn": r"$\mathrm{Attention}(Q,K,V)=\mathrm{softmax}\left(\frac{Q_{\mathrm{RoPE}}\,K_{\mathrm{RoPE}}^{\top}}{\sqrt{d_k}}\right)V$",
    "f_jsd": r"$\mathrm{JSD}(G\,\|\,O)=\frac{1}{2}D\left(G\,\|\,M\right)+\frac{1}{2}D\left(O\,\|\,M\right),\quad M=\frac{G+O}{2}$",
}


def crop_paper_figures():
    """Render each page with pdftocairo (smooth anti-aliasing; the figures are vector) and crop the figure."""
    FIG.mkdir(exist_ok=True)
    k = CROP_DPI / 300
    for pdf, page in sorted({(pdf, page) for pdf, page, _ in PAPER_FIGURES.values()}):
        stem = FIG / f"_{pdf.stem}_page{page}"
        subprocess.run(["pdftocairo", "-f", str(page), "-l", str(page), "-r", str(CROP_DPI), "-png", "-singlefile",
                        str(pdf), str(stem)], check=True, capture_output=True)
        img = Image.open(stem.with_suffix(".png"))
        for name, (pf, pg, box) in PAPER_FIGURES.items():
            if (pf, pg) == (pdf, page):
                img.crop(tuple(round(v * k) for v in box)).save(FIG / f"{name}.png", optimize=True)
        img.close()
        stem.with_suffix(".png").unlink()


def render_formulas():
    FORM.mkdir(exist_ok=True)
    plt.rcParams.update({"mathtext.fontset": "stix", "font.family": "STIXGeneral"})
    for name, tex in FORMULAS.items():
        fig = plt.figure(figsize=(0.01, 0.01))
        fig.text(0, 0, tex, fontsize=30, color="#1C2333")
        fig.savefig(FORM / f"{name}.png", dpi=150, transparent=True, bbox_inches="tight", pad_inches=0.06)
        plt.close(fig)


crop_paper_figures()
render_formulas()
prs = Presentation(TEMPLATE)
for sid in list(prs.slides._sldIdLst):  # drop the template's sample slides, keep its layouts
    prs.part.drop_rel(sid.rId)
    prs.slides._sldIdLst.remove(sid)
LAY = {l.name: l for l in prs.slide_layouts}


def ph(slide, idx):
    return next(p for p in slide.placeholders if p.placeholder_format.idx == idx)


MARKUP = re.compile(r"\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)|([_^])\{([^}]*)\}")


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


def formula(slide, name, left, top, scale=0.8):
    """A rendered formula at about the body text size (rendered at 30 pt, 150 dpi)."""
    w, _ = Image.open(FORM / f"{name}.png").size
    return picture(slide, FORM / f"{name}.png", left, top, width=w / 150 * scale)


def formula_fit(slide, name, left, top, max_w, scale=0.8):
    """formula(), shrunk if needed to fit max_w inches."""
    w, _ = Image.open(FORM / f"{name}.png").size
    return formula(slide, name, left, top, scale=min(scale, max_w * 150 / w))


def notes(slide, text):
    """Speaker notes; each line of text becomes a paragraph."""
    slide.notes_slide.notes_text_frame.text = text


def table(slide, rows, left, top, width, col_w, row_h=0.36, header="row"):
    """header="row": teal first row (column titles); header="col": teal first column (field names).
    row_h is one height for every row, or a list with one height per row. Cells take the slide text markup."""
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
            p = cell.text_frame.paragraphs[0]
            rich(p, str(val))
            head = (i == 0) if header == "row" else (j == 0)
            cell.fill.solid()
            cell.fill.fore_color.rgb = TEAL if head else (ROW_ALT if i % 2 == (0 if header == "row" else 1) else WHITE)
            for r in p.runs:  # theme "dark 1" is a light mint here: use the body text colour (links keep theirs)
                if head:
                    r.font.color.rgb = WHITE
                    r.font.bold = True
                elif r.hyperlink.address is None:
                    r.font.color.theme_color = MSO_THEME_COLOR.DARK_2
    return shape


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


def table_slide(title, rows, col_w, lines=(), row_h=0.36, note="", header="row"):
    """A table at the top of the content box, optional bullets below it."""
    heights = row_h if isinstance(row_h, list) else [row_h] * len(rows)
    top = TOP + sum(heights) + 0.15
    if lines:
        s = bullets(title, list(lines), body_box=(L, top, W, BOTTOM - top), note=note)
    else:
        s = title_only(title, note)
    table(s, rows, L, TOP, W, col_w, row_h=heights, header=header)
    return s


def fig_text(title, img, lines, img_w=None, img_h=None, note="", top_align=False, text_h=None):
    """Figure on the left, the two-column layout's right text column next to it (theme default text).
    top_align puts the figure at the top of the content box, text_h shortens the text column
    (both leave room for something underneath). Returns the slide and the text column's left edge."""
    s = prs.slides.add_slide(LAY["TITLE_AND_TWO_COLUMNS"])
    s.shapes.title.text = title
    left_col = ph(s, 1)
    left_col._element.getparent().remove(left_col._element)
    r = ratio(img)
    h = min(img_h if img_h else img_w / r, BOTTOM - TOP)
    w = h * r
    y = TOP if top_align else TOP + (BOTTOM - TOP - h) / 2
    picture(s, img, L, y, width=w, height=h)
    col = ph(s, 2)
    x = L + w + 0.25
    place(col, x, TOP, L + W - x, text_h or BOTTOM - TOP)
    fill(col.text_frame, lines)
    notes(s, note)
    return s, x


def fig_caption(title, img, lines, img_h, note=""):
    """Figure across the top (centred, height img_h), bullets in the space below it."""
    r = ratio(img)
    w = min(W, img_h * r)
    h = w / r
    top = TOP + h + 0.1
    s = bullets(title, lines, body_box=(L, top, W, BOTTOM - top), note=note)
    picture(s, img, L + (W - w) / 2, TOP, width=w)
    return s


def figs_caption(title, imgs, lines, img_h, note=""):
    """Several figures side by side across the top (same height), bullets below them."""
    widths = [img_h * ratio(i) for i in imgs]
    gap = 0.25
    top = TOP + img_h + 0.1
    s = bullets(title, lines, body_box=(L, top, W, BOTTOM - top), note=note)
    x = L + (W - sum(widths) - gap * (len(imgs) - 1)) / 2
    for img, w in zip(imgs, widths):
        picture(s, img, x, TOP, width=w)
        x += w + gap
    return s


def add_slide_number(slide, n):
    ids = [int(e.get("id")) for e in slide.shapes._spTree.iter(qn("p:cNvPr"))]
    slide.shapes._spTree.append(etree.fromstring(SLDNUM.format(id=max(ids) + 1, n=n)))


F = lambda n: FIG / f"{n}.png"

# ================================================================ title, source, presenter
title_slide("UniTraj", ["NeurIPS 2025", f"報告人：{PRESENTER}"],
            "今天報告的論文是 NeurIPS 2025 的 UniTraj。它想做的是軌跡資料的 foundation model：一個 pre-trained model，"
            "就能做 recovery、prediction、classification，也能直接用在沒看過的城市。最後我會說明它怎麼接到我 HW1 收集的高雄公車資料。")
table_slide("Paper Information", [
    ["Title", "UniTraj: Learning a Universal Trajectory Foundation Model from Billion-Scale Worldwide Traces"],
    ["Authors", "Yuanshao Zhu, James Jianqiao Yu, Xiangyu Zhao, Xun Zhou, Liang Han, Xuetao Wei, Yuxuan Liang"],
    ["Affiliations", "SUSTech、City University of Hong Kong、HKUST (Guangzhou)、Harbin Institute of Technology (Shenzhen)"],
    ["Venue", "NeurIPS 2025（39th Conference on Neural Information Processing Systems）"],
    ["Code", "[github.com/Yasoz/UniTraj](https://github.com/Yasoz/UniTraj)（Apache-2.0；含 pre-trained weights）"],
    ["Dataset", "WorldTrace：[Hugging Face](https://huggingface.co/datasets/OpenTrace/WorldTrace)、"
                "[ModelScope](https://www.modelscope.cn/datasets/opentrace/WorldTrace)（ODbL）"],
    ["Presenter", PRESENTER],
], [1.45, W - 1.45], row_h=[0.62, 0.62, 0.62, 0.4, 0.4, 0.4, 0.4], header="col",
    note="作者群是做 DiffTraj、ControlTraj 這系列軌跡生成研究的團隊；第一作者 Yuanshao Zhu 也是 ControlTraj 的第一作者，"
         "後面 generation 任務用的就是 ControlTraj。\n"
         "程式和資料都公開：GitHub 有訓練程式和 pre-trained weights（model.pt），WorldTrace 放在 Hugging Face 和 ModelScope，"
         "授權沿用 OpenStreetMap 的 ODbL（附錄 A.4）。這是我選它當期末專題方法的原因之一。")
bullets("Outline", [
    "**01　Introduction & Problem Definition**：motivation、problem statement、downstream tasks",
    "**02　Data Processing & Methodology**：WorldTrace、tokenization、ATR、STM、model architecture、RoPE",
    "**03　Results & Critical Reflection**：baselines、recovery、prediction、classification、generation、ablation study、limitations",
    "**04　Application to HW1 Dataset**：資料比較、HW1 結果、zero-shot 初步測試、期末規劃",
], note="依照課程建議的架構：先講論文要解決什麼問題，再講資料怎麼處理、模型怎麼設計，然後是實驗結果和討論，最後是怎麼用在我的資料上。")

# ================================================================ 01 introduction, problem definition
section("01　Introduction & Problem Definition")
table_slide("Motivation：Three Limitations", [
    ["Limitation", "Description", "UniTraj Design"],
    ["Task Specificity", "每個任務各需一個模型", "pre-trained encoder–decoder＋task adapter"],
    ["Regional Dependency", "跨城市時效果下降", "WorldTrace（70 國）；只用座標與時間，不用 POI、road network"],
    ["Data Sensitivity", "noise、sampling interval 不一、missing points", "resampling（ATR）＋masking（STM）"],
], [2.35, 2.85, 4.12], row_h=[0.4, 0.62, 0.62, 0.62],
    lines=["目標：如 NLP、CV 的 **foundation model**，以一個 pre-trained model 適用不同任務、地區與資料品質",
           "三項 challenges：**data preparation**、**pre-training strategy**、**model design**"],
    note="作者認為軌跡分析一直停在「一個任務、一個城市、一個模型」。三個限制各自對應一個設計：資料面用全球資料集，"
         "訓練面用 resampling 和 masking，模型面用可以接不同 adapter 的 encoder–decoder。\n"
         "論文在 related work 提到，TrajGDM、BIGCity、TrajFM 這類模型只處理部分任務；而很多 trajectory representation "
         "方法依賴 POI、road network 這些和地區綁在一起的資訊，換一個城市就得重新準備。")
fig_text("Overview", F("paper_fig1_overview"), [
    "**WorldTrace**：70 國、245 萬條軌跡的公開 dataset",
    "**Pre-training**：ATR 適應不同 sampling rate；STM 學習重建 masked points",
    "**Model**：encoder–decoder Transformer＋RoPE，接 adapter 做 recovery、prediction、classification、generation",
], img_w=5.9, note="左邊是資料收集，中間是 pre-training strategy 和模型，右邊是 downstream tasks。接下來依序講這三塊。")
s = bullets("Problem Definition", [
    "**Trajectory**：GPS 點序列 (lng, lat, t)，sampling interval Δt 可不固定",
    "**Universal Trajectory Modeling**：學函數 F，把軌跡映射成 representation h，並具備",
    (1, "**Task adaptability**：同一個 h 用於 recovery、prediction、classification 等"),
    (1, "**Region independence**：未在該城市訓練也能用（zero-shot）"),
    (1, "**Data-quality resilience**：sampling rate、長度、noise 不同都不需大量前處理"),
], body_box=(L, TOP, W, 2.35),
    note="形式上很單純：輸入只有經緯度和時間，輸出一個向量 h。難的是這個 h 要同時滿足三種能力，這也是後面每個設計要回答的問題。\n"
         "符號：τ 是一條軌跡，p_i 是第 i 個點，Δt_i 是它和前一點的時間差；F 把整條軌跡映射到 d 維的向量 h，論文的 d = 128。")
formula(s, "f_traj", L + 0.3, TOP + 2.45)
formula(s, "f_goal", L + 0.3, TOP + 3.05)
table_slide("Downstream Tasks", [
    ["Task", "Input", "Output", "Adaptation", "Metric"],
    ["Recovery", "遮蔽 50% 的軌跡", "masked points", "沿用 decoder", "MAE、RMSE"],
    ["Prediction", "歷史軌跡", "未來 5 點", "沿用 decoder", "MAE、RMSE"],
    ["Classification", "完整軌跡", "travel mode", "encoder＋pooling＋FC", "Accuracy"],
    ["Generation", "road segment 序列", "生成的軌跡", "encoder 取代 ControlTraj 的 RoadMAE", "density error"],
], [1.55, 2.0, 1.6, 2.77, 1.4], row_h=[0.38, 0.38, 0.38, 0.38, 0.58],
    lines=["**Classification**：GeoLife 4 類（walk、bus、bike、driving）；Grab-Posisi 2 類（car、motorcycle）",
           "**Generation**：用 ControlTraj 生成軌跡，評估與真實軌跡的空間分布是否相近",
           "**zero-shot**：只用 WorldTrace 訓練；**fine-tune**：在該 dataset 更新全部參數"],
    note="Recovery、prediction 直接用 pre-trained decoder，因為 pre-training 就是在重建被遮住的點；prediction 依 TrajFM 的設定預測未來 5 點。\n"
         "附錄 C.4：zero-shot 時，encoder 的輸出接一個 2–3 層、ReLU 的 MLP adapter（Eq. 51–52）；fine-tune 時 backbone 和 adapter 一起更新。\n"
         "Classification 只用 encoder，加 pooling 和 fully connected layers 輸出類別；分類的是 travel mode，"
         "GeoLife 依過去的設定取 walk、bus、bike、driving 四類，Grab-Posisi 是 car、motorcycle 兩類。\n"
         "Generation 比較特別：UniTraj 本身不生成軌跡，而是把 encoder 放進 ControlTraj 這個生成模型，"
         "取代它原本萃取 road segment 特徵的 RoadMAE，提供生成時的 condition。結果在 Results 的 generation 那一頁說明。")

# ================================================================ 02 data processing, representation, method
section("02　Data Processing & Methodology")
fig_text("WorldTrace Dataset", F("paper_fig4_worldtrace"), [
    "來源：**OSM GPS traces**，2021–2023、標記為 motorized；爬 6 個月得 450 萬條",
    "**Normalization**：resample 成 1 Hz",
    "**Filtering**：< 32 點或 < 100 m、速度 > 120 或 < 0.5 km/h、loop 軌跡",
    "**Calibration**：以 HMM map matching [4] 對齊道路（與 HW1 方法相同）",
    "結果：**245 萬條、70 國**，平均 6 分鐘、5.73 km、48 km/h",
], img_w=4.6, note="值得注意的是 calibration 這一步：作者用 HMM map matching 把點對齊道路。也就是說模型雖然不吃 road network，"
                     "訓練資料其實已經被路網校正過，這點在後面的 Limitations 會再提。\n"
                     "附錄 A 的細節：OSM 上有超過 1,100 萬條 2004 年以來的 GPS traces，作者只取 2021–2023 年、標記為 motorized 的；"
                     "為了不增加伺服器負擔沒有平行爬取，花了約 6 個月拿到約 450 萬條原始軌跡。\n"
                     "Normalization：高於 1 Hz 的片段取每一秒的第一個點；低於 1 Hz 的片段用 linear interpolation 補成每秒一點，"
                     "所以 1 Hz 的資料裡有一部分是內插出來的點。座標統一為 WGS84、小數 6 位。\n"
                     "Filtering 另外比較原始軌跡和 map matching 後軌跡的距離，偏離太遠的視為 outlier；"
                     "Calibration 的 HMM 用的 emission probability 同時考慮點到道路的距離和行進方向。\n"
                     "最後 245 萬條、88 億個原始點、平均 358 點；美國、中國、加拿大最多，非洲與部分亞洲偏少。")
s = bullets("Spatio-Temporal Tokenization", [
    "座標以第一點為原點（**relative coordinates**）：同樣的移動形狀在任何城市輸入都一樣 → region independence",
    "**Spatial embedding**：Conv1D（kernel size 1、no stride）；**temporal embedding**：Δt 經 linear layer",
    "兩者相加成一個 token；點與點的順序交給 **RoPE**",
    "不使用 POI、road network、absolute location → 換城市不需額外資料",
], body_box=(L, TOP, W, 2.3),
    note="這裡是 region independence 的第一個來源：把座標改成相對第一點的位移，代價是模型不知道自己在地球的哪裡。\n"
         "附錄 C.2：spatial embedding 是 Eq. 39，h_i^s = Conv1D([x_i, y_i]; θ_s)；論文原文是「We use a kernel size of 1 with no stride "
         "to capture local spatial dependencies」。\n"
         "Conv1D 沿著時間軸滑動，x、y 是兩個 input channel。每個 filter 寬 1（時間軸只看一個點）、深 2（x、y 兩個 channel），"
         "共 d = 128 個 filter，權重形狀 [128, 2, 1]，加上 bias 共 384 個參數（官方程式 nn.Conv1d(2, 128, 1, 1)）。"
         "所以每個點的輸出只由它自己的 (x_i, y_i) 決定，效果上和對每個點做 linear projection 一樣（這是我的理解，論文沒有這樣說）；"
         "鄰近點之間的關係要靠後面的 attention。\n"
         "Temporal embedding 是 Eq. 40：h_t = W_t Δt + b_t，W_t 是 d × 1，所以只是把秒數乘上一個向量；兩者逐元素相加成 h_i（Eq. 41）。\n"
         "輸出時 decoder 先預測相對座標，再加回第一點的經緯度（Eq. 49）。")
formula(s, "f_norm", L + 0.3, TOP + 2.45)
formula(s, "f_embed", L + 0.3, TOP + 3.05)
s, _ = fig_text("Adaptive Trajectory Resampling（ATR）", F("paper_fig6_resampling"), [
    "**Dynamic Multi-Scale Resampling**：依長度 n 決定保留比例 R(n)",
    (1, "n ≤ 36 全留、n ≥ 600 只留 35%，中間 log 遞減"),
    (1, "目的：減少長軌跡的 redundancy 與 O(n²) 計算量"),
    "**Interval Consistent Resampling（ICR）**：每隔 Δt 取一個點（Eq. 3）",
    (1, "Δt 隨機選取（random time intervals）"),
    (1, "目的：Δt 不再和地區綁在一起"),
], img_h=3.0, top_align=True, text_h=2.95,
    note="圖的藍線是 linear、橘線是 log。上圖：log 的保留比例在 36 點之後馬上快速下降，所以短軌跡反而保留得比 linear 少；"
         "下圖：log 的取樣點數隨長度單調增加，上限約 210 點（600 × 0.35，剛好接近模型 200 點的輸入長度），"
         "linear 則會衝到約 235 點再變少。論文說 log 能保留短軌跡幾乎所有資訊，其實只在 n ≤ 36 成立。\n"
         "【Dynamic Multi-Scale Resampling 的推導（附錄 B.1.1，Corollary 1）】\n"
         "(1) 取樣後點數 m = R(n)·n：n ≤ n_min 全留；n ≥ n_max 時 m 固定為上限；中間對 R(n)·n 微分求極值，說明 m 有上界（Eq. 9–11）。\n"
         "(2) 資訊量假設 I(τ) ∝ n^α，0 < α < 1，例如 α ≈ 0.7（約 70% 的點帶有效資訊）；保留的資訊比例 η = (m/n)^α = R(n)^α（Eq. 12–13）。\n"
         "(3) 計算量 C ∝ n^β，Transformer 的 β ≈ 2；效率提升 γ = (n/m)^β = R(n)^(−β)（Eq. 14–15）。\n"
         "(4) 目標是最大化 η·γ = R(n)^(α−β)。因為 α < β，R 越小越好，所以需要下限 R_min 保住最少的資訊（Eq. 16）。\n"
         "(5) 資訊密度 D(n) = I/n ∝ n^(α−1)，越長的軌跡每個點帶的資訊越少；最佳比例應跟著它：R_opt(n) ∝ n^(α−1)（Eq. 17–18）。\n"
         "(6) log 的導數 dR/dn ∝ −1/n，和 dR_opt/dn ∝ −1/n^(2−α)（α = 0.7 時是 −1/n^1.3）的趨勢接近，所以選 log（Eq. 19–20）。\n"
         "我的觀察：照這個推導，R_opt 在 n 小的時候下降最快，正好和「保留短軌跡」的說法相反，和 Fig. 6 一致。\n"
         "【ICR 的推導（附錄 B.1.2，Corollary 2）】\n"
         "每個地區 r 的取樣間隔有自己的分布 P(Δt | r) ≈ N(μ_r, σ_r²)。H(D, T) = H(D) + H(T | D)；H(T | D) 高代表 Δt 和地區強烈相關，"
         "模型可能靠 Δt 認出地區。ICR 讓 H(T′ | D) → 0，不同地區的輸入分布 P(τ′ | D1) ≈ P(τ′ | D2)，縮小 domain gap（Eq. 23–26）。"
         "Eq. 27：間隔固定後，相鄰點距離的比例就是速度的比例，所以 relative speed 仍然保留。\n"
         "【ICR 的新座標怎麼來】論文 Eq. 3 是 τ′ = {p_{k_j} | k_j = 1 + (j − 1)Δt}：WorldTrace 已統一成 1 Hz（每秒一點），"
         "所以每隔 Δt 個點取一個原有的點，經緯度和時間都是原本的值，不產生新座標，也不需要校準。\n"
         "官方程式（dataset.py）的做法不同：用 pandas 的 resample(Δt 秒).mean()，把時間切成 Δt 秒的格子，"
         "每格內所有點的經緯度取平均當新座標，時間標成格子的起點。新座標是平均出來的點，等於做了 moving average，"
         "轉彎處會稍微往內縮；而且平均位置大約對應格子的中間時刻，標的卻是起點。"
         "另外程式只對 30% 長度 ≥ 360 點的軌跡做 ICR（Δt 依長度取 3–15 秒），其餘軌跡走 Dynamic Multi-Scale Resampling 的隨機抽點，間隔不固定。")
formula_fit(s, "f_R", L + 3.0 * ratio(F("paper_fig6_resampling")) + 0.3, BOTTOM - 0.62, W - 3.0 * ratio(F("paper_fig6_resampling")) - 0.35)
fig_caption("Self-supervised Trajectory Masking（STM）", F("paper_fig7_masking"), [
    "**mask ratio 50%**；訓練時每條軌跡依機率選一種 masking strategy",
    "Random、Block、Key Points（RDP [3] 找出的 key points）、Last N，模擬的情境見下一頁",
], img_h=2.45, note="這是原論文附錄的 Fig. 7：左邊是原始軌跡，右邊是四種 masking strategy，橘色是被遮的點。\n"
                    "附錄 B.2 給了每一種的定義：Random 是均勻抽樣（Eq. 28）；Block 是從某個 k 開始連續 b 點（Eq. 29）；"
                    "Key Points 是 RDP 演算法挑出來的點（Eq. 30、Algorithm 1）；Last N 是最後 N 點（Eq. 31）。\n"
                    "RDP：連接首尾，找離這條線最遠的點，距離超過門檻 ε 就保留它，再對左右兩段遞迴；"
                    "保留下來的就是決定軌跡形狀的轉折點。")
table_slide("Masking Strategies", [
    ["Strategy", "Masked Points", "Purpose（Appendix B.2）", "Probability"],
    ["Random Masking", "均勻隨機抽點", "sensor failures、temporary GPS signal loss；學 short- 與 long-range dependencies", "0.70"],
    ["Key Points Masking", "RDP 找出的 key points", "sharp turns、notable speed changes 等決定軌跡形狀的點", "0.15"],
    ["Last N Masking", "最後 N 點", "模擬 trajectory prediction：由 historical observations 推估未來位置", "0.10"],
    ["Block Masking", "連續 b 點", "extended sensor failures、tunnels、urban canyons；學 long-range dependencies", "0.05"],
], [2.1, 1.85, 4.02, 1.35], row_h=[0.4, 0.58, 0.58, 0.58, 0.58],
    lines=["**mask ratio 50%** 最佳（Fig. 3d）",
           "作者主張混合多種 strategy 較接近真實的 missing pattern（Eq. 38，未附證明）"],
    note="Purpose 欄是附錄 B.2 和正文 4.2 節對每種 strategy 的說明：Random 模擬感測器故障或暫時失去 GPS 訊號；"
         "Key Points 讓模型專注在急轉彎、速度明顯變化這些決定形狀的點；Last N 直接模擬 prediction；"
         "Block 模擬長時間的訊號中斷，例如隧道、高樓間的 urban canyon。機率取自原論文 Table 5。\n"
         "【混合 masking 的論證（附錄 B.2，Corollary 3）】把真實的缺漏寫成條件分布 P(τ̃ | τ)；每種 strategy M_i 會產生自己的缺漏分布。"
         "訓練目標是在各種 masked trajectory 下重建原軌跡，等於同時學 P(τ) 和各種退化機制（Eq. 33–34）。"
         "作者定義 coverage：多種 strategy 聯集涵蓋的缺漏型態比任一單一 strategy 多（Eq. 35–36），"
         "並主張混合分布和真實缺漏分布的 KL divergence 小於任一單一 strategy（Eq. 38）。\n"
         "這兩個式子都只是主張，沒有證明；而且 Table 4 顯示拿掉 Block Masking 反而在 4 個 dataset 更好，所以混合不一定比較好。")
s, _ = fig_text("Asymmetric Encoder–Decoder", F("paper_fig8_architecture"), [
    "**Encoder**（8 blocks）只處理 visible points，輸出 representation h",
    "**Decoder**（4 blocks）：visible tokens＋mask tokens 依原順序排回，重建 masked points",
    "每個 block：RoPE self-attention、FFN、Pre-LN；4 heads、d = 128，共 2.38M parameters",
    "Loss 只計算 **masked positions**",
], img_w=5.4, top_align=True, note="架構借用影像的 Masked Autoencoder：encoder 只處理看得到的點，遮一半時 encoder 的計算量少一半以上；"
                   "decoder 比較淺，只負責把被遮的點補回來。Downstream tasks 用的是 encoder 的輸出。\n"
                   "附錄 C.3 的細節：FFN 是兩層、GELU（Eq. 44）；每個 sub-block 都有 layer normalization 和 residual connection"
                   "（文字寫 Pre-LN，但 Eq. 45–46 寫成 LayerNorm(H + Attention(H)) 的 Post-LN 形式）。"
                   "Decoder 的輸出經 W_o（2 × d）投影回座標，再加回第一點的經緯度（Eq. 49）。\n"
                   "訓練設定：Adam、learning rate 1e-3 搭配 scheduler、200 epochs、batch size 1024、early stopping，"
                   "在 A100 / L40s 上訓練。附錄 D.4 比較了不同的 encoder / decoder 數量，作者認為不對稱的設計能在參數少的情況下維持效果。")
formula(s, "f_loss", L + 1.2, TOP + 5.4 / ratio(F("paper_fig8_architecture")) + 0.04, scale=0.65)  # under Fig. 8's caption
s, x = fig_text("Rotary Position Embedding（RoPE）[2]", F("roformer_fig1_rope"), [
    "UniTraj 的 self-attention 採用 RoFormer [2] 提出的 **RoPE**",
    "query、key 每兩維視為一個平面，依 position m 旋轉 mθ_{i}（不同維度頻率不同）",
    "旋轉後的內積只和 **relative position** n - m 有關（下式）",
    "**Long-term decay**：relative distance 越大，內積上界越小（RoFormer §3.4.3、Fig. 2）",
], img_w=5.2, text_h=2.75,
    note="這張圖出自 RoPE 的原始論文 RoFormer。上半部是二維的情況：位置 m 的向量 (x1, x2) 旋轉 mθ1 的角度；"
         "下半部是高維的情況：每兩維一組，各自用不同的頻率 θ_i 旋轉。\n"
         "【推導（RoFormer §3.2–3.4）】二維時把 query 寫成複數 (W_q x_m)·e^{imθ}、key 寫成 (W_k x_n)·e^{inθ}，"
         "內積取實部 Re[(W_q x_m)(W_k x_n)* · e^{i(m−n)θ}]，位置只剩下差 m − n。"
         "推廣到 d 維時，R^d_{Θ,m} 是 d/2 個 2 × 2 旋轉矩陣組成的 block-diagonal matrix，θ_i = 10000^(−2(i−1)/d)；"
         "因為 R_mᵀ R_n = R_{n−m}，得到投影片上的式子。\n"
         "Long-term decay 用 Abel summation 證明：內積的上界正比於 Σ|S_j|，S_j = Σ_{k<j} e^{i(m−n)θ_k}，"
         "這個值隨 |m − n| 增加而變小（RoFormer Fig. 2）。直覺是距離越遠的兩個 token 關聯越弱。\n"
         "和文字一樣，RoPE 編碼的是序列中的位置，不是空間距離；空間資訊在 token 內容（座標的 embedding）裡。")
formula_fit(s, "f_rope_rel", x, TOP + 2.85, L + W - x - 0.05, scale=0.7)
s, x = fig_text("RoPE in UniTraj", F("roformer_fig2_decay"), [
    "**Self-attention with RoPE**：encoder、decoder 每個 block 的 Q、K 都套用（Eq. 43）",
    "**旋轉方式**：h_{i} 分成前後兩半，旋轉 θ_{i}（Eq. 42）",
    (1, "i：第幾個點；k：第幾組維度；d：embedding 維度"),
    "**Position**：resample 後的點序號；padding 200 點，可延伸到 512 點",
    "**目的**：保留 relative position（short-term movements、long-range directionality）",
], img_h=2.45, top_align=True, text_h=2.55,
    note="這頁講 UniTraj 怎麼用 RoPE（附錄 C.2、C.3、C.5）。左圖是 RoFormer 3.4.3 節的 Fig. 2；"
         "下方依序是 UniTraj 的 Eq. 42、θ_i 的定義（兩者截自原論文 p.25）和 Eq. 43。\n"
         "【Eq. 42 與 θ_i】把 embedding h_i 分成前半 h_i(1) 和後半 h_i(2)，兩半配成平面一起旋轉，角度 θ_i = i / 10000^(2k/d)。"
         "i 是位置：第幾個點（0、1、2…，最多 512）；k 是第幾組維度（0 到 d/2 − 1）；d 是 embedding 維度 128。"
         "所以角度 = i × 10000^(−2k/d)：i 決定轉幾步，k 決定每一步轉多快。"
         "k = 0 每個點轉 1 弧度，約 6.3 個點轉一圈；k = 63 每個點只轉約 1.2 × 10⁻⁴ 弧度，要約 5.4 萬個點才轉一圈。"
         "論文寫成 θ_i，其實同時和 i、k 有關；RoFormer 的寫法是頻率 θ_k = 10000^(−2k/d)，角度是 m·θ_k。"
         "官方程式是每個 head 各自旋轉，d = 32、k = 0 到 15。\n"
         "【Eq. 43】旋轉後的 Q、K 做一般的 scaled dot-product attention，encoder 和 decoder 的每個 block 都這樣做。"
         "RoPE 不需要為每個 position 學一個 embedding，所以訓練時 padding 到 200 點，推論時可以延伸到 512 點（程式的上限 max_seq_len）。\n"
         "【√d_k】d_k 是每個 head 的 key 維度（程式中 = 32）。假設 q、k 每一維獨立、平均 0、變異數 1，"
         "q·k 是 d_k 項相加，變異數是 d_k、標準差是 √d_k。不除的話 d_k 越大 score 越大，softmax 幾乎只選最大的那一個，"
         "梯度變得很小；除以 √d_k 讓 score 的變異數回到 1（Vaswani et al. 2017，§3.2.1 scaled dot-product attention）。"
         "旋轉不改變向量長度，所以加了 RoPE 以後這個縮放一樣適用。\n"
         "【Position 怎麼來】軌跡點和文字一樣，position 就是它在序列中的序號：resample 後的第 1、2、3… 個點，"
         "不是 timestamp，也不是座標。RoPE 只用這個序號決定旋轉角度；時間的資訊另外由 Δt 的 temporal embedding 加進 h_i。"
         "官方程式裡，序列最前面多一個 cls token（序號 0），軌跡點從 1 開始。"
         "另外 encoder 先把 visible tokens 隨機打亂再送進 Transformer，序號是打亂後的順序；decoder 把順序排回來之後，序號才對應軌跡的先後。\n"
         "【前後兩半】RoFormer 是相鄰兩維 (2i, 2i+1) 配成一個平面；Eq. 42 是前半第 k 維和後半第 k 維配成一個平面，兩維用同一個角度旋轉。"
         "這只是維度的排列方式不同，q = W_q x、k = W_k x 是學出來的線性投影，排列可以被 W_q、W_k 吸收，"
         "所以 relative position 的性質（R_mᵀ R_n = R_{n−m}）不變。前提是 q、k 用同一種切法、同一組頻率，程式有做到。"
         "Eq. 42 寫成對 h_i 旋轉；程式實際是對每個 head 的 q、k 旋轉，符合 Eq. 43 的 Q_RoPE、K_RoPE。\n"
         "【Fig. 2：long-term decay】RoPE 的內積可以寫成複數相乘：把 q、k 每兩維配成一個複數，"
         "內積 = Re[Σ_i h_i e^{i(m−n)θ_i}]，h_i = q_[2i:2i+1] k*_[2i:2i+1]（RoFormer Eq. 35）。"
         "令 S_j = Σ_{k<j} e^{i(m−n)θ_k}，用 Abel summation（分部求和）改寫後取絕對值，"
         "得到上界 max|h_{i+1} − h_i| × Σ|S_{i+1}|（Eq. 36–37）。前一項由 q、k 的內容決定，後一項只和 relative distance m − n 有關；"
         "Fig. 2 的縱軸 relative upper bound 就是 (1/(d/2))·Σ|S_j|，橫軸是 relative distance。"
         "RoFormer 的解讀（§3.3）：relative distance 越遠的兩個 token，connection 應該越少。\n"
         "【不是嚴格遞減】RoFormer 證明的是「上界」整體隨距離下降；曲線有起伏，因為它是很多不同頻率的 cos 疊加。"
         "起伏不是設計目標，好處來自這個設計的其他性質（以下是我的整理，不是論文的說法）："
         "(1) 只是軟性的先驗：上界下降，但遠處的點若內容重要（例如轉彎處），學到的 q、k 仍可以給它高分；"
         "(2) 多頻率：高頻的維度對相鄰幾步很敏感，分得出近距離的先後（short-term movements），"
         "低頻的維度轉得很慢，200 步內幾乎不變，保留長距離的資訊（long-range directionality）；"
         "(3) 每個 relative distance 對應一組獨特的角度組合，像時鐘的時針和分針，模型分得出「差 3 步」和「差 4 步」。"
         "想要嚴格遞減也有其他作法，例如 ALiBi 在 score 上直接加一個隨距離線性變小的 bias（Press et al., ICLR 2022）。\n"
         "【和其他 position embedding 比】"
         "(1) Absolute（Transformer 的 sinusoidal、BERT／ViT 的 learned table）：把位置向量加到 token 上，score 裡混著內容和位置的交叉項，"
         "相對距離只能間接學；learned table 只能用到訓練時的最大長度。"
         "(2) Relative（Shaw et al. 2018、T5 的 relative bias）：在 attention 裡為每個距離加一個學出來的向量或 bias，"
         "超過某個距離通常共用同一個值；需要額外參數，也要改寫 attention 的計算。"
         "(3) RoPE：q、k 各自依自己的絕對位置旋轉，內積卻只剩相對距離（RoFormer 摘要：encodes the absolute position with a rotation matrix "
         "and meanwhile incorporates the explicit relative position dependency）。不需要參數、沒有位置表，旋轉不改變向量長度；"
         "RoFormer 列出的性質是 flexibility of sequence length、decaying inter-token dependency、可用在 linear self-attention。"
         "對 UniTraj 來說，同一段移動不管出現在序列第 10 點還是第 100 點，attention 的方式都一樣，和 relative coordinates 的想法一致"
         "（論文 C.2：preserve relative positional information through rotational symmetry）。"
         "要注意：RoPE 用在比訓練更長的序列時表現不一定穩定，LLM 後來發展了 position interpolation 等改良。\n"
         "【軌跡上的 distance】這裡的 distance 是序列序號的差，不是公尺；只有經過 ICR、間隔固定時，序號差才正比於時間差"
         "（官方程式只對部分軌跡做 ICR，見 ATR 那頁的備忘稿）。自繪的 RoPE 示意圖（d = 128）放在 UniTraj_notes.md。")
# Eq. 42 and the theta_i definition are paper crops (600 dpi) shown at one scale; Eq. 43 is mathtext at a similar size
crop_scale = 3.1 / Image.open(F("paper_eq42_rope")).size[0]  # inches per 600-dpi pixel
row = [(F("paper_eq42_rope"), crop_scale * Image.open(F("paper_eq42_rope")).size[0]),
       (F("paper_theta_rope"), 1.35 * crop_scale * Image.open(F("paper_theta_rope")).size[0]),  # inline fraction: enlarged
       (FORM / "f_attn.png", Image.open(FORM / "f_attn.png").size[0] / 150 * 0.5)]
gap, mid = 0.4, TOP + 2.55 + (BOTTOM - TOP - 2.55) / 2  # vertical centre of the band under the figure and the text
fx = L + (W - sum(w for _, w in row) - gap * (len(row) - 1)) / 2
for path, w in row:
    picture(s, path, fx, mid - w / ratio(path) / 2, width=w)
    fx += w + gap
bullets("Masking＋RoPE：從座標學習移動規律", [
    "Decoder 的 **mask token** 沒有座標，位置資訊來自 RoPE",
    "attention 依 **relative position** 組合 visible points，近的點權重較大（long-term decay）",
    "要把點放對，就得依時間比例內插、方向連續、對齊轉彎 → 學到移動規律",
    "四種 masking strategy 提供不同情境：零星缺點（Random）、連續缺段（Block）、轉折點（Key Points）、預測未來（Last N）",
    "relative coordinates＋relative position → 不分城市、時段 → **zero-shot**",
], note="這是老師建議深入討論的地方。被遮的 token 沒有座標，只有 RoPE 給的位置。"
        "它要猜出自己的座標，只能從「我離每個 visible point 差幾步」去組合鄰居的資訊；"
        "加上 ICR 讓每一步是固定的 Δt，大量資料訓練下，這個組合方式就變成了速度、轉彎這些移動規律。")

# ================================================================ 03 results, discussion
section("03　Results & Critical Reflection")
table_slide("Experimental Setup", [
    ["Dataset", "Region", "Type", "Sampling Interval"],
    ["WorldTrace（test：10 萬條）", "70 國", "motorized", "統一成 3 秒"],
    ["Chengdu", "成都", "taxi", "多為 3 秒"],
    ["Xi'an", "西安", "taxi", "同 Chengdu"],
    ["GeoLife", "北京", "walk、bike、car 等", "不規則，常很長"],
    ["Grab-Posisi", "雅加達、新加坡", "ride-hailing", "不固定"],
    ["Porto", "波爾圖", "taxi", "15 秒"],
], [2.9, 2.0, 2.4, 2.02], row_h=0.34,
    lines=["**Recovery**：隨機遮蔽 50% 的點，以 MAE、RMSE（公尺）評估",
           "**Baselines**：Linear、DHTR、Transformer、DeepMove、TrajBERT、TrajFM；classification 另有 GRU、LSTM、STGN、TrajFormer"],
    note="六個 dataset 涵蓋高品質的 taxi 資料，也有取樣很不規則的 GeoLife。最稀疏的是 Porto 的 15 秒，這點和我的資料比較有關。\n"
         "附錄 D.1：WorldTrace 先挑出 110 萬條高品質軌跡（去掉長時間停留與 loop），100 萬條訓練、10 萬條測試；"
         "測試集不做訓練時的 resampling、masking，只統一成每 3 秒一點，方便做 zero-shot 評估。"
         "Chengdu、Xi'an 是滴滴 GAIA 開放資料的 taxi 軌跡，Xi'an 是 2016 年 11 月；GeoLife 是 182 位使用者在北京三年的資料，交通方式很多；"
         "Grab-Posisi 是 8.4 萬條雅加達、新加坡的叫車軌跡；Porto 是 ECML/PKDD 2015 競賽的 taxi 資料，每 15 秒一點。\n"
         "MAE、RMSE 用地理距離計算，單位是公尺（Eq. 53–54）。\n"
         "【Baselines，整理表在 UniTraj_notes.md 3.2】論文分成兩類：traditional deep learning models（Linear、DHTR、Transformer、DeepMove）"
         "和 pre-trained models（TrajBERT、TrajFM）。DHTR 先還原到 grid 再用 Kalman filter 校正；DeepMove 用 historical attention 抓週期性；"
         "TrajBERT 用 BERT 式的遮蔽預測還原稀疏軌跡；TrajFM 也是軌跡 foundation model，但用 POI 描述區域，在 Table 2 大多數欄位是最強的 baseline。"
         "Linear 論文沒有說明是什麼。論文刻意不比較用 POI、road network 的方法，因為它們依賴區域資訊。")
fig_caption("Results：Trajectory Recovery", F("paper_table2_recovery"), [
    "**fine-tune** 在 6 個 dataset 皆最佳；**zero-shot** 只在 3 個勝過 baseline",
    "sampling 越不規則、越稀疏（GeoLife、Grab、Porto），zero-shot 越落後",
    "**Improvement(%)**：對該欄最佳 baseline；紅色向上較佳、藍色向下較差",
], img_h=2.25, note="Zero-shot 是完全沒看過該 dataset 的情況。它在高品質、密集取樣的 WorldTrace、Chengdu、Xi'an 已經勝過所有 baseline，"
                   "但在 GeoLife、Grab、Porto 輸給專門訓練的 baseline（TrajBERT、TrajFM），要 fine-tune 才追回來。"
                   "取樣越稀疏 zero-shot 越吃力，這和我 60 秒的資料直接相關。\n"
                   "Improvement 的算法：(最佳 baseline − UniTraj) / 最佳 baseline。論文沒有在表下說明，但數字可以逐欄驗算："
                   "除了 GeoLife 的最佳 baseline 是 TrajBERT，其他欄都是 TrajFM。正文的例子：GeoLife fine-tune 的 MAE 23.23，"
                   "比 TrajBERT 的 34.53 少 32.73%。\n"
                   "驗算時發現一個小筆誤：GeoLife RMSE 的 zero-shot 應該是 (63.89 − 43.24) / 43.24 = 47.76%，表上印 47.46。")
figs_caption("Results：Prediction, Classification", [F("paper_table3_prediction"), F("paper_fig2_classification")], [
    "**Prediction**（Table 3）：未來 5 點；fine-tune 比最佳 baseline 少 15–46%",
    "**Classification**（Fig. 2）：travel mode，GeoLife 4 類、Grab-Posisi 2 類",
    "fine-tune 最佳（78.8%、79.3%）；只訓練 classifier head 為 71.3%、64.2%",
], img_h=2.3, note="Prediction 是預測未來 5 點，Improvement 的算法和 Table 2 一樣，對最佳 baseline："
                    "WorldTrace、Chengdu 的最佳是 DeepMove，GeoLife 是 TrajBERT。fine-tune 的 MAE 比最佳 baseline 少 46%（WorldTrace）、"
                    "21%（Chengdu）、20%（GeoLife），RMSE 最少的是 GeoLife 的 15%。作者歸功於 Last N Masking；"
                    "但 zero-shot 在 Chengdu（42.75 m）輸給 DeepMove（36.31 m）。\n"
                    "Classification 依過去研究的設定：GeoLife 取 walk、bus、bike、driving 四類，Grab-Posisi 分 car、motorcycle；"
                    "baseline 是 GRU、LSTM、STGN、TrajFormer，指標是 accuracy（Eq. 55）。"
                    "只訓練 classifier head 時，GeoLife 71.3% 已經高於 GRU、LSTM，但低於 STGN（76.8%）和 TrajFormer（78.4%）；"
                    "fine-tune 後兩個 dataset 都是最佳。這說明 encoder 的 representation 已經含有一部分 travel mode 的資訊。")
s, x = fig_text("Results：Trajectory Generation", F("paper_fig9_generation"), [
    "**Task**：依 ControlTraj [5] 的設定，以 road segment 序列為條件生成軌跡（不含 temporal attributes）",
    "**UniTraj 的角色**：encoder 取代 ControlTraj 的 RoadMAE，提供 conditioned trajectory embeddings",
    "**Density error**：城市切成 16×16 grid，比較生成 G 與原始 O 的點分布（JSD，越低越好）",
    "Chengdu：0.0039 → 0.0037；不重新訓練直接用於 Xi'an：0.0171 → 0.0152",
], img_h=3.55, text_h=2.9,
    note="這是附錄 D.2.4 的 generation 任務。ControlTraj 是同一群作者 KDD 2024 的軌跡生成模型，"
         "依照路網拓樸（一段 road segment 序列）當條件，用 diffusion model 生成 GPS 軌跡；它原本用 RoadMAE 萃取 road segment 的特徵。"
         "UniTraj 把這個元件換成自己的 encoder，用來測試 encoder 的 representation 好不好。\n"
         "Density error 是 Eq. 56：把城市切成 16 × 16 個格子，數每一格裡的軌跡點，得到生成軌跡的分布 G 和原始軌跡的分布 O，"
         "再算兩者的 Jensen–Shannon divergence。它只比較整體的空間分布，不比較單一條軌跡，也不評估時間。\n"
         "結果：在 Chengdu 訓練和生成，density error 從 0.0039 降到 0.0037（少 5.1%）；"
         "不重新訓練直接生成西安的軌跡，ControlTraj 是 0.0171，加上 UniTraj 是 0.0152。\n"
         "Fig. 9 是熱度圖，越亮代表軌跡點越密：第一列是 Chengdu，第二列是轉到 Xi'an；"
         "(a)(d) 是真實資料，(b)(e) 是 ControlTraj，(c)(f) 是 ControlTraj＋UniTraj。作者說加上 UniTraj 後在路口等複雜路段的速度變化比較真實，"
         "但論文沒有給這部分的量化數字。")
formula_fit(s, "f_jsd", x, TOP + 3.0, L + W - x - 0.05, scale=0.6)
fig_caption("Dataset & Model Study", F("paper_fig3_study"), [
    "(a) **Data volume**：到 1M 條明顯變好；完整 2.45M 條反而略差（noise）→ quality 與 quantity 同樣重要",
    "(b) **Diversity**：WorldTrace 訓練對 GeoLife、Porto 泛化較好；Chengdu 訓練只在相似的 Xi'an 最好",
    "(c)(d) encoder 到 8 blocks 後持平；**mask ratio 50%** 最佳",
], img_h=1.95, note="(a) 很有意思：資料不是越多越好，加進 noise 比較多的資料反而變差。(b) 說明多樣性帶來泛化。(d) 支持 50% 的 mask ratio。\n"
                    "附錄 D.3：(a) 的 high-quality 子集是把完整 WorldTrace 去掉環狀軌跡、停留點太多和太稀疏的軌跡，得到 100 萬條，"
                    "再從中切出 1 萬、50 萬條的子集。(b) 選 Chengdu 對照，是因為它品質很高，而且和 Xi'an 的收集標準相同。\n"
                    "附錄 D.4：encoder 數量試 2、4、6、8、12，對應的 decoder 是 2、2、4、4、6，attention heads 是 2、2、2、4、8。")
fig_caption("Ablation Study", F("paper_table4_ablation"), [
    "**Dynamic Multi-Scale Resampling**：拿掉後 MAE 增為 13–42 倍",
    "**Interval Consistent Resampling**：Porto 拿掉後 MAE 78 → 1,724 m",
    "拿掉 **Block Masking** 反而 4 個 dataset 更好；完整 UniTraj 只在 GeoLife 最佳",
], img_h=1.72, note="這張表我覺得是全篇最值得討論的：以 MAE 來看，完整的 UniTraj 只在 GeoLife 最好；"
                    "拿掉 Block Masking 在 WorldTrace、Chengdu、Xi'an、Grab 都更好，Porto 則是拿掉 Key Points Masking 最好。"
                    "作者的解釋是 Block Masking 對高頻資料是多餘的難度。Dynamic Multi-Scale Resampling 唯一的例外是 Porto，影響小（78 → 93 m），其他 dataset 都變成十幾到四十幾倍。")
table_slide("Discussion：Design vs. Evidence", [
    ["Design", "Problem Addressed", "Evidence"],
    ["relative coordinates＋RoPE", "Regional Dependency", "zero-shot 在 3 個 dataset 勝出（Table 2）"],
    ["Dynamic Multi-Scale Resampling", "長度不一、計算量", "拿掉後 MAE 變為 13–42 倍（Table 4）"],
    ["Interval Consistent Resampling", "sampling rate 因地區而異", "Porto 拿掉後 78 → 1,724 m（Table 4）"],
    ["mask ratio 50%", "missing points、noise", "50% 最佳（Fig. 3d）"],
    ["多樣的 pre-training data", "generalization", "泛化優於只用 Chengdu 訓練（Fig. 3b）"],
], [2.75, 2.15, 4.42], row_h=0.48,
    note="把設計和證據對起來看：每個設計都對應前面說的一個限制，而且大多有實驗支持。比較弱的是 masking 組合，消融結果並不一致。")
bullets("Discussion：Limitations", [
    "**Masking 組合**：拿掉 Block Masking 在 4 個 dataset 結果較好；混合 strategy 的論證（Eq. 38）沒有附證明",
    "**門檻**：n_{min}、n_{max}、R_{min} 沒有 sensitivity analysis；Fig. 6 中 log 在短軌跡保留的點比 linear 少，和文中說法不同",
    "**取樣密度**：評估多為 3 秒取樣、隨機遮 50%，最稀疏是 Porto 的 15 秒；60 秒以上的稀疏軌跡還沒有驗證",
    "**Baseline**：表中的 Linear 是深度學習模型，沒有和最簡單的 linear interpolation 比較",
    "**Road network**：模型不使用路網，但 WorldTrace 前處理用了 HMM map matching，路網資訊間接進入訓練資料",
], note="這頁整理我認為最值得注意的幾點，前兩點是方法設計，後三點和結論能推廣到哪裡有關。\n"
        "【Masking 組合】Table 4：拿掉 Block Masking 在 WorldTrace、Chengdu、Xi'an、Grab 都更好，Porto 則是拿掉 Key Points Masking 最好；"
        "附錄 B.2 的 Corollary 3（混合分布和真實缺漏分布的 KL divergence 較小）只是主張，沒有證明。\n"
        "【門檻】n_min = 36 大約是資料過濾的下限（少於 32 點的軌跡被刪掉）；n_max × R_min = 600 × 0.35 = 210，"
        "剛好接近模型 200 點的輸入長度，看得出是配合模型設定，但論文沒有討論。"
        "Corollary 1 的推導本身也指向短軌跡要快速降低保留比例（R_opt ∝ n^(α−1)），和「保留短軌跡」的說法不一致。\n"
        "【取樣密度】masked point 離觀測點只有幾秒（48 km/h × 6 秒 ≈ 80 m），所以論文的數字不能直接當成 60 秒資料的預期，這也是我期末要驗證的。\n"
        "【Baseline】相鄰點只差幾秒時，linear interpolation 的誤差不會到 Table 2 裡 Linear 的 400 多公尺，所以那個 Linear 應該是學出來的模型；"
        "在 HW1 裡 linear interpolation 其實很強。論文也刻意排除使用 road network 的方法（MTrajRec、RNTrajRec），理由是不符合 region independence。\n"
        "【Road network】HMM map matching 和我 HW1 用的方法相同。模型的輸出不保證在路上，這是期末要和 HMM 比較的地方。\n"
        "其他沒放上投影片的點：(1) relative coordinates 丟掉 absolute location 與時段，對固定路線的公車，「在哪裡、幾點」本身是很強的線索；"
        "(2) 時間用和前一點的差 Δt、座標用和第一點的差，兩者不對稱，論文沒有討論；"
        "(3) 沒有 RoPE 和其他 position embedding 的比較；(4) 2.38M parameters，spatial embedding 的 kernel size 1，鄰近點的關係全靠 attention。\n"
        "作者自己在附錄 E.1 承認的限制：WorldTrace 的地理分布不均（非洲、部分亞洲偏少）；只收 motorized，可能不適用行人；"
        "訓練與部署需要不少計算資源；只用座標和時間，沒有整合路網、交通狀況、POI 這些情境資訊。")
bullets("Reflection", [
    "把 recovery 變成 **self-supervised pre-training**：masking 即 recovery，不需人工標註",
    "**ICR** 讓相鄰 position 間隔固定的 Δt，RoPE 的 relative position 才有時間意義",
    "Masking strategy 要對應資料真正的 **missing pattern**：HW1 是固定 60 秒加上斷訊 → regular subsampling 與 Block Masking 比 Random 更貼近",
    "**Region independence** 與在地知識是取捨：先以通用模型學一般移動規律，再用在地資料 fine-tune",
], note="這幾點會直接影響我期末專題的做法：masking strategy 要改成我資料真正會發生的缺漏，fine-tune 時把在地資訊補回來。")

# ================================================================ 04 application to the HW1 dataset
section("04　Application to HW1 Dataset")
table_slide("HW1 Dataset vs. WorldTrace", [
    ["Item", "UniTraj（WorldTrace）", "HW1 Kaohsiung Bus"],
    ["Sampling Interval", "train 1 秒、test 3 秒", "60 秒"],
    ["Points per Trip", "32–600（平均 358）", "中位數 46（P10–P90：15–76），最多 244"],
    ["Trip Duration", "平均 6 分鐘", "中位數 46 分鐘"],
    ["Step Distance", "約 13 m（48 km/h × 1 秒）", "中位數 242 m"],
    ["Vehicle", "motorized（未區分）", "bus：固定路線、會停站"],
    ["Preprocessing", "1 Hz、filtering、HMM calibration", "去除重複回報、異常車速、總站停留；依間隔與路線切成單趟"],
], [2.0, 3.25, 4.07], row_h=[0.34, 0.34, 0.34, 0.34, 0.34, 0.34, 0.56],
    lines=["**取樣間隔 60 秒**，是論文最稀疏資料（Porto，15 秒）的 4 倍",
           "**長度**：最多 244 點；超過 padding 長度 200 的只有 3 趟，切成兩段",
           "Dynamic Multi-Scale Resampling 的 R(46) ≈ 0.75 會再丟 1/4 的點 → 關閉"],
    note="最大的差別是取樣密度：論文相鄰兩點大概十幾公尺，我們是兩百多公尺。所以我會把 Dynamic Multi-Scale Resampling 關掉，避免把已經很稀的資料再丟掉。\n"
         "【長度】官方程式把每條軌跡 padding 到 200 點，超過的會被截掉；RoPE 最多到 512。HW1 的 18,767 趟最長 244 點，"
         "超過 200 的只有 3 趟、沒有超過 256 的，所以這 3 趟切成兩段即可，其他設定和預訓練一樣。"
         "若之後的資料超過 512 點，作法相同：切成有重疊的幾段分別還原，重疊處取中間段的結果。\n"
         "【為什麼是 60 秒（Q&A 備用）】HW1 每 60 秒向 TDX 抓一次。TDX 的運輸資料使用指引把批次更新（六都市區公車）的即時性寫成"
         "「60 秒（每分鐘更新一次）」，所以當時以每分鐘抓取設計。2026-11-25 實測每 15 秒抓一次（172 輛車、4 分鐘）："
         "同一輛車的 GPS 時間大多每 20 或 40 秒更新，中位數 30 秒，比文件寫的快，來源實際上能提供約兩倍密的點。"
         "原因是高雄市的來源端每 30 秒整批送一次（SrcUpdateTime 每 30 秒變一次），車機大約每 20 秒回報，"
         "所以每輛車的新點間隔是 20 或 40 秒、平均 30 秒；TDX 最快就是這個頻率。"
         "10/16–10/19 的資料無法重抓；60 秒是我們的抓取間隔，不是 TDX 的硬性限制。\n"
         "HW1 前處理（gps_clean.py）的四步：\n"
         "(1) dedup：同一台車、同一個 GPS 時間的重複紀錄只留一筆，這些是平台重送的同一筆資料。\n"
         "(2) speed spike：某個點和前一點、和後一點換算的速度都超過上限（市區 100 km/h、國道快線 130 km/h），就視為異常車速；"
         "四天內出現 5 次以上異常車速的車整台刪除，其他車只刪含異常車速的那一趟。\n"
         "(3) layover：公車在總站或車庫停著時還會持續回報。連續停在 30 m 內的點視為停留：趟次開頭只留出發點、結尾只留到站點，"
         "趟次中間停超過 10 分鐘的切掉，並在那裡把趟次拆開。\n"
         "(4) trip segmentation：同一台車整天的回報，在間隔超過 5 分鐘、或路線、方向改變時切成不同的趟次。")
fig_caption("Masking Strategies on HW1", F("own_masking_hw1"), [
    "60 秒一點：Random Masking 遮一半後，visible points 常相隔 2 分鐘以上",
    "HW1 的 missing pattern 是行駛中斷訊（> 150 秒 1,125 次）→ 最像 **Block**",
    "HW1 評估用 **regular subsampling**（每 k 點留 1 點），fine-tune 時要加入",
], img_h=2.2, note="這張是我用 HW1 的一趟橘 20B 畫的，把論文的四種 masking strategy 套上去。可以看到在 60 秒的取樣下，"
                    "遮掉一半以後點就很稀了。我的資料真正會發生的缺漏，和 HW1 用來評估的「每 k 點留 1 點」，"
                    "都和論文預設的 strategy 不同，所以期末 fine-tune 時要改成貼近我的資料。")
table_slide("HW1 Results", [
    ["Metric（HMM／linear）", "k = 2", "k = 4", "k = 8"],
    ["MAE（m）", "**108.0**／121.4", "**157.2**／182.8", "**266.7**／308.5"],
    ["Cross-track error（m）", "**26.3**／42.2", "**56.4**／96.6", "**127.9**／188.1"],
    ["Along-track error（m）", "**97.0**／99.3", "**128.2**／130.1", "**196.9**／203.9"],
    ["Within 30 m of official route", "**90.2%**／61.1%", "**80.3%**／35.3%", "**65.7%**／18.1%"],
], [3.32, 2.0, 2.0, 2.0], row_h=0.36,
    lines=["k：每 k 點留 1 點（約 k 分鐘）；HMM 的 MAE 比最好的 baseline 少 **11–12%**",
           "HMM 主要減少 **cross-track error**（32–42%）；**along-track error** 各方法幾乎相同 → 剩下的誤差在時間",
           "UniTraj 從資料學速度變化 → 可能改善 along-track error；但不懂 road network，cross-track error 可能變差"],
    note="數字全部來自 HW1（repair_eval_summary.csv、route_shape_check.csv），評估方式沒有改：224 趟測試趟次，每 k 點留 1 點，被遮掉的真實 GPS 點當答案。"
         "表中每一格是「HMM／linear interpolation」，粗體為較好的一方。\n"
         "MAE 的最好 baseline：k = 2 是 linear interpolation（121.4），k = 4、8 是 Kalman＋RTS（179.5、302.2），"
         "HMM 分別少 11.0%、12.4%、11.7%。\n"
         "Cross-track error 是垂直行進方向的誤差（偏離道路），HMM 比 linear 少 38%、42%、32%；"
         "along-track error 是沿行進方向的誤差（時間估錯），HMM 只比 linear 少 1.5–3.4%。\n"
         "最後一列用官方路線線形驗證（HMM 沒用到官方路線，可當獨立答案）：越稀疏，HMM 的還原點越容易偏離官方路線，"
         "k = 8 降到 66%，但 linear interpolation 只有 18%。"
         "HW1 另一個指標「15 m 內有道路」HMM 是 98.9%（k = 4），因為它的輸出都在路網上；但那條路不一定是這條路線走的路，所以和官方路線比會低一些。\n"
         "HW1 的結論是：HMM 把點放回道路上做得很好，但「什麼時候到哪裡」這個時間方向的誤差，所有方法都差不多。"
         "這正是 UniTraj 這類從資料學速度規律的模型可能補上的地方。")
table_slide("Preliminary Zero-shot Test", [
    ["Setting", "MAE（m）", "Median（m）"],
    ["model.pt，Δt 照實際輸入（約 60 秒）", "7,493", "5,683"],
    ["model.pt，Δt ÷ 20 再輸入（約 3 秒）", "649", "173"],
    ["linear interpolation", "**206**", "**160**"],
], [5.32, 2.0, 2.0], row_h=0.34,
    lines=["500 趟 HW1 公車，每趟隨機遮 50% 的點；各列用同一批軌跡、同一組遮點",
           "**Δt ÷ 20**：座標不變，只把 interval embedding 的輸入縮進訓練範圍 1–15 秒",
           "MAE 仍是 linear interpolation 的 3 倍 → 期末需 **fine-tune**"],
    note="【實驗方式（Final/project/check_pretrained.py）】從 HW1 清理後的資料隨機抽 500 趟（10–200 點），每趟隨機遮一半的點，起點不遮，"
         "因為座標以起點為原點。輸入照官方 TrajectoryDataset 的格式：經緯度減去起點、再用 repo 的 mean／std 正規化，padding 到 200 點，"
         "Δt 以秒為單位；遮蔽位置照 repo 的做法補到 100 個，不足的落在 padding。各列用的是同一批軌跡、同一組被遮的點。\n"
         "第一列 Δt 照實際：直接給實際的秒數，大多在 60 秒左右。訓練時 Δt 只有 1–15 秒，interval embedding 又是對秒數直接做 linear，"
         "60 秒的輸入超出訓練範圍，輸出完全失效（MAE 7.5 km）。\n"
         "第二列 Δt ÷ 20：座標和遮點都不變，只把每個 Δt 除以 20 再輸入，60 秒變 3 秒，HW1 常見的 49–71 秒變成 2.5–3.6 秒。"
         "這只是換單位，不需要額外資料，也保留了間隔的變化。但模型會以為相鄰兩點只差 3 秒、卻相距約 240 m（約 290 km/h），"
         "和訓練時看過的移動不一致，所以 median 173 m 接近 linear，平均 649 m 還是大很多。\n"
         "表上不列的兩個參考：(1) 每個被遮的點都猜成該趟起點（完全不動），MAE 6.0 km；第一列的 7.5 km 比它還差，表示 60 秒的輸入讓模型完全失效。"
         "(2) 同架構但未訓練的模型 MAE 約 56 km，確認 model.pt 是訓練過的權重。\n"
         "model.pt 本身：2,376,194 個 parameters、8 個 encoder blocks、4 個 decoder blocks，和論文一致。")
bullets("Final Project Plan", [
    "**Task**：trajectory recovery，評估沿用 HW1（每 k 點留 1 點，k = 2、4、8）",
    "**Data**：HW1 清理後的 18,767 趟；HW1 的 tuning／test trips 不參與訓練",
    "**Fine-tune**：載入 model.pt 時 W_{t} ÷ 20，讓 Δt 落在訓練範圍；masking 改成每 k 點留 1 點，關閉 Dynamic Multi-Scale Resampling",
    "**兩組對照**：",
    (1, "不縮放 W_{t}，直接 fine-tune → 縮放有沒有幫助"),
    (1, "不載入 model.pt，同架構從頭訓練 → pre-training 有沒有幫助"),
    "**比較**：HMM、linear、spline、Kalman；MAE／RMSE、along／cross-track error、官方路線 30 m 內比例",
    "**Fine-tune 後**：模型特化為 60 秒的公車資料；預期改善 along-track error，cross-track 仍可能輸 HMM",
], note="評估方式完全沿用 HW1，這樣 UniTraj 的數字可以直接和 HMM 比。每 k 點留 1 點，等於遮掉 50%、75%、87.5% 的點。\n"
        "【Δt 的縮放】interval embedding 是 h_t = W_t·Δt + b_t，所以輸入 Δt ÷ 20，和把 W_t 除以 20 再輸入原始秒數完全等價"
        "（用 model.pt 實測，兩者輸出相同）。因此只在載入時把 W_t 這 128 個數除以 20，之後資料一律用原始秒數，不用一直除。"
        "這和 LLM 的 Position Interpolation 是同一個想法：把新的數值範圍縮進訓練過的範圍，再 fine-tune。"
        "縮放只處理數值範圍；60 秒、相鄰點約 240 m 的移動規律，要靠 fine-tune 的資料來學。\n"
        "【對照組】不縮放直接 fine-tune，看縮放這個初始化有沒有幫助；同架構從頭訓練，看進步是來自 pre-training，"
        "還是任何 Transformer 用這些資料訓練都做得到。\n"
        "【Fine-tune 後的影響】(1) 模型會特化成 60 秒的高雄公車資料：Δt 和步長的關聯改成約 240 m 一步，"
        "拿去處理真正 3 秒一點的資料會出錯，通用用途仍用原本的 model.pt。"
        "(2) 預訓練學到的一般移動規律可能被部分覆蓋，這也是要和從頭訓練比的原因。"
        "(3) 預期改善 along-track（時間方向）的誤差，因為模型能從資料學到公車的加減速和停站；"
        "UniTraj 不知道路網，cross-track 可能仍輸 HMM。"
        "(4) 用還原點算速度分布、和真實速度比，檢查有沒有學到不合理的速度。")
bullets("Conclusion", [
    "UniTraj 以全球軌跡 pre-training，只用座標與時間，就能做 recovery、prediction、classification",
    "**關鍵設計**：ICR 固定 Δt、RoPE 編碼 relative position、masking 把 recovery 變成 self-supervised pre-training",
    "**限制**：評估偏密集取樣、未與 linear interpolation 及 road-network 方法比較、masking 組合需依資料調整",
    "**期末**：在 60 秒的高雄公車資料上，驗證它能否補足 HMM 在時間方向的誤差",
], note="總結：這篇最有價值的是用 masking 加 RoPE，只從座標就學到移動規律；最需要小心的是它的評估都在密集取樣的資料上。謝謝大家。")
REFERENCES = [  # only the works cited on the slides
    "[1] Y. Zhu et al. UniTraj: Learning a universal trajectory foundation model from billion-scale worldwide traces. NeurIPS, 2025.",
    "[2] J. Su et al. RoFormer: Enhanced transformer with rotary position embedding. Neurocomputing, 2024（arXiv:2104.09864, 2021）.",
    "[3] D. H. Douglas and T. K. Peucker. Algorithms for the reduction of the number of points required to represent a digitized line or its caricature. Cartographica, 1973.",
    "[4] P. Newson and J. Krumm. Hidden Markov map matching through noise and sparseness. ACM SIGSPATIAL GIS, 2009.",
    "[5] Y. Zhu et al. ControlTraj: Controllable trajectory generation with topology-constrained diffusion model. KDD, 2024.",
]
bullets("References", REFERENCES)

for n, slide in enumerate(prs.slides, 1):
    if n > 1:  # no number on the cover
        add_slide_number(slide, n)
prs.save(OUT)
print("slides:", len(prs.slides), "->", OUT)
