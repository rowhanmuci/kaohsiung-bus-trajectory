"""Build the HW2 paper-proposal deck (report/HW2_proposal.pptx) on the HW1 Google Slides template.

Two candidate papers, each with: title / authors / venue / year, problem formulation (task, inputs, outputs),
why it fits spatio-temporal databases, novelty and significance, and applicability to the HW1 dataset
(syllabus p.13: concise, at most 500 words per paper).

The framework figures are cropped from the papers' PDFs (HW2/*.pdf) with pdftoppm into figures/.
Upload the output to Google Slides and download the PDF from there.

Run: python build_pptx.py [out.pptx]
"""
import json
import re
import subprocess
import sys
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.oxml.ns import qn
from pptx.util import Inches

HERE = Path(__file__).resolve().parent
HW2 = HERE.parent
TEMPLATE = HW2.parent / "HW1" / "report" / "template.pptx"
FIG = HERE / "figures"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "HW2_proposal.pptx"
_me = HW2.parent / "personal.json"  # name and student ID; kept out of git
ME = json.loads(_me.read_text(encoding="utf-8")) if _me.exists() else {"name": "（姓名）", "student_id": "（學號）"}
TEAL, ROW_ALT, WHITE = RGBColor(0x4D, 0xB6, 0xAC), RGBColor(0xF3, 0xF3, 0xF3), RGBColor(0xFF, 0xFF, 0xFF)
L, W, TOP, BOTTOM = 0.34, 9.32, 1.38, 5.05  # content box (inches)
SLDNUM = ('<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
          'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
          '<p:nvSpPr><p:cNvPr id="{id}" name="Slide Number {id}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
          '<p:nvPr><p:ph type="sldNum" idx="12"/></p:nvPr></p:nvSpPr><p:spPr/>'
          '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="r"/>'
          '<a:fld id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum"><a:rPr lang="zh-TW"/><a:t>{n}</a:t></a:fld>'
          '<a:endParaRPr lang="zh-TW"/></a:p></p:txBody></p:sp>')

# (pdf, page, crop box in pixels at 300 dpi) for each paper's framework figure
FIGURES = {
    "unitraj_fig1": ("1_main_UniTraj_NeurIPS2025.pdf", 2, (435, 285, 2108, 825)),
    "bigcity_fig2": ("2_candidate_BIGCity_ICDE2025.pdf", 4, (195, 195, 1260, 1518)),
}


def crop_figures():
    FIG.mkdir(exist_ok=True)
    for name, (pdf, page, box) in FIGURES.items():
        stem = FIG / f"_{name}_page"
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "300", "-png", "-singlefile",
                        str(HW2 / pdf), str(stem)], check=True, capture_output=True)
        page_png = stem.with_suffix(".png")
        Image.open(page_png).crop(box).save(FIG / f"{name}.png")
        page_png.unlink()


crop_figures()
prs = Presentation(TEMPLATE)
for sid in list(prs.slides._sldIdLst):  # drop the template's sample slides, keep its layouts
    prs.part.drop_rel(sid.rId)
    prs.slides._sldIdLst.remove(sid)
LAY = {l.name: l for l in prs.slide_layouts}


def ph(slide, idx):
    return next(p for p in slide.placeholders if p.placeholder_format.idx == idx)


def rich(paragraph, text):
    """Write text into a paragraph; _{...} becomes a subscript run and ^{...} a superscript run."""
    pos = 0
    for m in re.finditer(r"([_^])\{([^}]*)\}", text):
        if m.start() > pos:
            paragraph.add_run().text = text[pos:m.start()]
        r = paragraph.add_run()
        r.text = m.group(2)
        r.font._rPr.set("baseline", "-25000" if m.group(1) == "_" else "30000")
        pos = m.end()
    if pos < len(text):
        paragraph.add_run().text = text[pos:]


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


def table(slide, rows, left, top, width, col_w, row_h=0.36, header="row"):
    """header="row": teal first row (column titles); header="col": teal first column (field names).
    row_h is one height for every row, or a list with one height per row."""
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
            text = str(val)
            bold = text.startswith("**") and text.endswith("**") and len(text) > 4
            rich(p, text[2:-2] if bold else text)
            head = (i == 0) if header == "row" else (j == 0)
            cell.fill.solid()
            cell.fill.fore_color.rgb = TEAL if head else (ROW_ALT if i % 2 == (0 if header == "row" else 1) else WHITE)
            for r in p.runs:  # theme "dark 1" is a light mint here: use the body text colour
                if head:
                    r.font.color.rgb = WHITE
                    r.font.bold = True
                else:
                    r.font.color.theme_color = MSO_THEME_COLOR.DARK_2
                    r.font.bold = bold or None
    return shape


def bullets(title, lines, body_box=None):
    s = prs.slides.add_slide(LAY["TITLE_AND_BODY"])
    s.shapes.title.text = title
    body = ph(s, 1)
    fill(body.text_frame, lines)
    if body_box:
        place(body, *body_box)
    return s


def paper_slide(title, info, lines):
    """Paper facts as a field / value table on top, the problem formulation as bullets below it.
    info rows are (field, value, lines the value wraps to)."""
    heights = [0.2 + 0.24 * n for _, _, n in info]
    top = TOP + sum(heights) + 0.15
    s = bullets(title, lines, body_box=(L, top, W, BOTTOM - top))
    table(s, [[f, v] for f, v, _ in info], L, TOP, W, [0.9, W - 0.9], row_h=heights, header="col")
    return s


def fig_text(title, img, lines, img_w=None, img_h=None):
    """Figure on the left, the two-column layout's right text column next to it (theme default text)."""
    s = prs.slides.add_slide(LAY["TITLE_AND_TWO_COLUMNS"])
    s.shapes.title.text = title
    left_col = ph(s, 1)
    left_col._element.getparent().remove(left_col._element)
    r = ratio(img)
    h = min(img_h if img_h else img_w / r, BOTTOM - TOP)
    w = h * r
    y = TOP + (BOTTOM - TOP - h) / 2
    picture(s, img, L, y, width=w, height=h)
    col = ph(s, 2)
    x = L + w + 0.25
    place(col, x, TOP, L + W - x, BOTTOM - TOP)
    fill(col.text_frame, lines)
    return s


def title_only(title):
    s = prs.slides.add_slide(LAY["TITLE_ONLY"])
    s.shapes.title.text = title
    return s


def add_slide_number(slide, n):
    ids = [int(e.get("id")) for e in slide.shapes._spTree.iter(qn("p:cNvPr"))]
    slide.shapes._spTree.append(etree.fromstring(SLDNUM.format(id=max(ids) + 1, n=n)))


F = lambda n: FIG / f"{n}.png"

# ---------------------------------------------------------------- final choice (page 1, as the review asked), motivation
paper_slide("最終選定論文：UniTraj", [
    ("標題", "UniTraj: Learning a Universal Trajectory Foundation Model from Billion-Scale Worldwide Traces", 2),
    ("作者", "Yuanshao Zhu, James Jianqiao Yu, Xiangyu Zhao, Xun Zhou, Liang Han, Xuetao Wei, Yuxuan Liang", 2),
    ("出處", "NeurIPS 2025（Conference on Neural Information Processing Systems）", 1),
], [
    "兩篇候選論文都已通過，選定 UniTraj 作為論文報告與期末專題",
    "報告重點：Masking 與 RoPE 如何只從連續的時空座標學到移動規律",
    f"{ME['name']}　{ME['student_id']}　HW2 論文提案",
])
bullets("研究動機：HW1 留下的問題", [
    "HW1 資料：高雄市公車即時 GPS（TDX，每 60 秒一筆），清理後 4 天、890,024 個點、18,767 趟",
    "HW1 方法：HMM 地圖匹配＋沿路網內插，MAE 比最好的 baseline 少 11–12%",
    "剩下的問題",
    (1, "沿行進方向的誤差（時間估錯）占大部分：等速內插不懂停站、紅燈"),
    (1, "點越稀疏越容易走錯路：每 8 分鐘留 1 點時，只有 66% 的還原點在公車路線上"),
    "HW2 目標：找 2024 年後、能從資料學到移動與時間規律的軌跡模型，用在同一份資料上",
])

# ---------------------------------------------------------------- candidate 1: UniTraj
paper_slide("候選論文一：UniTraj", [
    ("標題", "UniTraj: Learning a Universal Trajectory Foundation Model from Billion-Scale Worldwide Traces", 2),
    ("作者", "Yuanshao Zhu, James Jianqiao Yu, Xiangyu Zhao, Xun Zhou, Liang Han, Xuetao Wei, Yuxuan Liang", 2),
    ("出處", "NeurIPS 2025（Conference on Neural Information Processing Systems）", 1),
], [
    "問題：建立通用的軌跡基礎模型，同一個預訓練模型可做修復、預測、分類，也能用在沒看過的城市",
    "輸入：原始 GPS 軌跡 τ = {(lng_{i}, lat_{i}, t_{i})}，取樣間隔可以不固定",
    "輸出：軌跡表示 h ∈ ℝ^{d}；接上 decoder 輸出被遮住的點（修復）或未來的點（預測）",
])
fig_text("UniTraj：方法概覽", F("unitraj_fig1"), [
    "WorldTrace：OSM 公開的 GPS 軌跡，70 國、245 萬條",
    "Adaptive Trajectory Resampling：依長度調整取樣率、統一時間間隔",
    "Self-supervised Trajectory Masking：四種遮點方式，學習重建被遮的點",
    "Encoder–decoder Transformer（RoPE），只用經緯度與時間，不需要路網",
    "圖：原論文 Fig. 1",
], img_w=5.8)
bullets("UniTraj：與課程的關聯和應用", [
    "為什麼屬於時空資料庫",
    (1, "處理的是移動物件軌跡（位置隨時間變化），修復缺漏點正是課程的資料修正（data correction）"),
    (1, "學到的軌跡表示可用於相似軌跡查詢、分類等時空查詢"),
    "創新性與重要性",
    (1, "第一個用 70 國資料預訓練的軌跡基礎模型；重採樣和遮點策略讓模型不受取樣頻率、地區影響，zero-shot 就能用在新城市"),
    "應用到 HW1 資料",
    (1, "清理後的 18,767 趟就是 (lng, lat, t) 序列：先 zero-shot，再用部分趟次 fine-tune"),
    (1, "沿用 HW1 的遮點實驗（每 2／4／8 分鐘留 1 點），直接和 HMM 及三種 baseline 比 MAE／RMSE"),
])

# ---------------------------------------------------------------- candidate 2: BIGCity
paper_slide("候選論文二：BIGCity", [
    ("標題", "BIGCity: A Universal Spatiotemporal Model for Unified Trajectory and Traffic State Data Analysis", 2),
    ("作者", "Xie Yu, Jingyuan Wang, Yifan Yang, Qian Huang, Ke Qu", 1),
    ("出處", "IEEE ICDE 2025（International Conference on Data Engineering）", 1),
], [
    "問題：一個模型同時處理軌跡（個體移動）和交通狀態（路段車流）的多種任務，不必每個任務各訓練一個模型",
    "輸入：路網，以及 ST-unit 序列（路段, 該時段的交通狀態, 時間）加上文字任務提示",
    "輸出：依任務而定，例如修復時輸出被遮位置的路段與時間，或旅行時間、未來的交通狀態",
])
fig_text("BIGCity：方法概覽", F("bigcity_fig2"), [
    "ST-unit：用（路段, 交通狀態, 時間）統一表示軌跡和交通狀態",
    "ST tokenizer：GAT 編碼靜態路網和動態交通狀態，cross attention 融合成 token",
    "Task-oriented prompt：文字指令＋任務 token 指定要做的任務",
    "骨幹是 GPT-2＋LoRA，8 種任務共用一組參數",
    "圖：原論文 Fig. 2",
], img_h=BOTTOM - TOP)
bullets("BIGCity：與課程的關聯和應用", [
    "為什麼屬於時空資料庫",
    (1, "以路網為空間基礎的移動物件（network-constrained），同時處理軌跡和路段交通狀態的時間序列"),
    (1, "任務涵蓋旅行時間估計、相似軌跡搜尋、軌跡修復、交通狀態預測"),
    "創新性與重要性",
    (1, "第一個多任務、多資料模態（MTMD）的時空模型；3 個資料集、8 種任務都勝過 18 個 baseline，修復任務勝過 Linear+HMM、MTrajRec、RNTrajRec"),
    "應用到 HW1 資料",
    (1, "HW1 地圖匹配的結果已經是路段序列，可直接轉成 ST-unit；交通狀態用公車速度彙整，或加入同期收集的 VD 車流資料"),
    (1, "評估路段層級的修復準確率，以及公車的旅行時間估計"),
])

# ---------------------------------------------------------------- comparison, references
s = title_only("兩篇比較")
table(s, [
    ["", "UniTraj（最終選定）", "BIGCity（備選）"],
    ["輸入", "原始 GPS 點（經緯度、時間）", "地圖匹配後的路段序列＋交通狀態"],
    ["是否需要路網", "不需要", "需要（OSM）"],
    ["修復的輸出與評估", "座標；MAE／RMSE（公尺）", "路段與時間；準確率、Macro-F1"],
    ["和 HW1 比較", "直接沿用 HW1 遮點實驗", "需另建路段層級的評估"],
    ["模型規模", "238 萬參數，fine-tune 負擔小", "GPT-2＋LoRA；原論文用 4 張 H800"],
    ["程式碼", "github.com/Yasoz/UniTraj，附 WorldTrace", "github.com/bigscity/BIGCity"],
    ["風險", "不懂路網，還原點可能離開道路", "原論文每城 38–102 萬條軌跡，我們只有 1.9 萬趟"],
], L, TOP, W, [2.0, 3.66, 3.66], row_h=0.42)
bullets("參考資料", [
    "[1] Y. Zhu, J. J. Yu, X. Zhao, X. Zhou, L. Han, X. Wei, and Y. Liang. UniTraj: Learning a universal trajectory foundation model from billion-scale worldwide traces. NeurIPS, 2025.",
    "[2] X. Yu, J. Wang, Y. Yang, Q. Huang, and K. Qu. BIGCity: A universal spatiotemporal model for unified trajectory and traffic state data analysis. ICDE, 2025.",
    "[3] P. Newson and J. Krumm. Hidden Markov map matching through noise and sparseness. ACM SIGSPATIAL GIS, 2009.",
    "[4] 交通部 TDX 運輸資料流通服務平臺 https://tdx.transportdata.tw/",
])

for n, slide in enumerate(prs.slides, 1):
    add_slide_number(slide, n)
prs.save(OUT)
print("slides:", len(prs.slides), "->", OUT)
