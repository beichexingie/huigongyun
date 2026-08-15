from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = ROOT / "设计文档.md"
OUTPUT = ROOT / "设计文档.docx"
ASSET_DIR = ROOT / ".huigongyun_data" / "design_assets"
ARCHITECTURE_IMAGE = ASSET_DIR / "current_architecture.png"

BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
INK = "0B2545"
MUTED = "667085"
LIGHT_GRAY = "F2F4F7"
LIGHT_BLUE = "E8EEF5"
WHITE = "FFFFFF"
TABLE_WIDTH_DXA = 9360
TABLE_INDENT_DXA = 120


def font_path(size: int) -> str:
    candidates = [
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/msyh.ttf"),
        Path("C:/Windows/Fonts/simhei.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return ""


def make_architecture_image() -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    width, height = 1800, 980
    image = Image.new("RGB", (width, height), "#F7F9FC")
    draw = ImageDraw.Draw(image)
    fp = font_path(24)
    fp_small = font_path(19)
    fp_title = font_path(31)
    font_title = ImageFont.truetype(fp_title, 31) if fp_title else ImageFont.load_default()
    font = ImageFont.truetype(fp, 24) if fp else ImageFont.load_default()
    small = ImageFont.truetype(fp_small, 19) if fp_small else ImageFont.load_default()

    draw.rounded_rectangle((40, 30, width - 40, 110), radius=14, fill="#17365D")
    draw.text((74, 53), "交互层  |  index.html  ·  cad_workspace.html", fill="white", font=font_title)
    draw.rounded_rectangle((40, 140, width - 40, 220), radius=14, fill="#2E74B5")
    draw.text((74, 164), "app.py 编排中心  |  HTTP API · 异步任务 · 阶段检查点 · 安全下载", fill="white", font=font)

    boxes = [
        (55, 280, 420, 535, "#E8EEF5", "资料解析", [
            "ProjectSourceAnalysisService",
            "ReportService / OCR",
            "DWG Converter / CAD Region",
        ]),
        (485, 280, 850, 535, "#E8EEF5", "BOM 融合", [
            "ConstrainedBomFusionService",
            "pipeline/bom_generator.py",
            "柜体、物料、约束与数量",
        ]),
        (915, 280, 1280, 535, "#EAF3EE", "知识与检索", [
            "KnowledgeBase",
            "WebResearchService",
            "可选 Serper",
        ]),
        (1345, 280, 1745, 535, "#FFF3D9", "报价与导出", [
            "QuoteService",
            "ExcelExport",
            "校验、JSON / Excel",
        ]),
    ]
    for x1, y1, x2, y2, fill, title, lines in boxes:
        draw.rounded_rectangle((x1, y1, x2, y2), radius=16, fill=fill, outline="#B8C4D4", width=3)
        draw.text((x1 + 22, y1 + 22), title, fill=f"#{INK}", font=font_title)
        for idx, line in enumerate(lines):
            draw.text((x1 + 22, y1 + 86 + idx * 47), line, fill="#344054", font=small)

    arrow_y = 408
    for start, end in [(420, 485), (850, 915), (1280, 1345)]:
        draw.line((start + 8, arrow_y, end - 10, arrow_y), fill="#667085", width=5)
        draw.polygon([(end - 10, arrow_y), (end - 28, arrow_y - 12), (end - 28, arrow_y + 12)], fill="#667085")

    draw.rounded_rectangle((160, 625, 1640, 885), radius=16, fill="#FFFFFF", outline="#B8C4D4", width=3)
    draw.text((195, 653), "运行数据与知识存储", fill=f"#{INK}", font=font_title)
    storage = [
        ("项目输入目录", 210),
        (".huigongyun_data/project_runs", 610),
        (".huigongyun_data/knowledge_base", 1110),
    ]
    for label, x in storage:
        draw.rounded_rectangle((x, 730, x + 390, 825), radius=10, fill="#F2F4F7", outline="#D0D5DD", width=2)
        draw.text((x + 18, 762), label, fill="#344054", font=small)
    for start, end in [(270, 610), (785, 1110), (1300, 1110)]:
        if start < end:
            draw.line((start, 535, start, 710), fill="#98A2B3", width=3)
            draw.line((start, 710, end, 710), fill="#98A2B3", width=3)
        else:
            draw.line((start, 535, start, 710), fill="#98A2B3", width=3)
            draw.line((start, 710, end + 390, 710), fill="#98A2B3", width=3)
    draw.text((65, 925), "真实实现路径：解析 → 约束融合 → 知识/检索 → 报价/校验/导出；模型和网络能力均可降级。", fill=f"#{MUTED}", font=small)
    image.save(ARCHITECTURE_IMAGE)


def set_run_font(run, name="Microsoft YaHei", size=11, color=None, bold=None, italic=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Calibri")
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Calibri")
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color.lstrip("#"))
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def shade_cell(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(TABLE_INDENT_DXA))
    tbl_ind.set(qn("w:type"), "dxa")
    grid = tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            cell.width = Inches(widths[idx] / 1440)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths[idx]))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_page_field(paragraph):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, text, end])


def add_toc(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-3" \\h \\z \\u '
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "目录将在 Word 中更新"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, text, end])


def style_document(doc):
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for style_name, size, color, before, after in [
        ("Heading 1", 16, BLUE, 16, 8),
        ("Heading 2", 13, BLUE, 12, 6),
        ("Heading 3", 12, DARK_BLUE, 8, 4),
    ]:
        style = doc.styles[style_name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    header.text = ""
    r = header.add_run("慧工云低压成套电气智能 BOM 与报价系统")
    set_run_font(r, size=9, color=MUTED)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.text = ""
    r = footer.add_run("设计文档  ·  ")
    set_run_font(r, size=9, color=MUTED)
    add_page_field(footer)
    for r in footer.runs:
        set_run_font(r, size=9, color=MUTED)

    settings = doc.settings.element
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    update.set(qn("w:val"), "true")


def add_title_page(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run("技术设计文档")
    set_run_font(r, size=13, color=BLUE, bold=True)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run("慧工云低压成套电气智能 BOM 与报价系统")
    set_run_font(r, size=25, color=INK, bold=True)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(18)
    r = p.add_run("以当前 feature/final 分支真实实现为准")
    set_run_font(r, size=12, color=MUTED)
    meta = doc.add_table(rows=3, cols=2)
    set_table_geometry(meta, [1900, 7460])
    rows = [
        ("版本", "2026-08"),
        ("文档范围", "需求理解、架构设计、数据结构、核心流程、算法选择、关键规则"),
        ("参考边界", "竞赛试题与 huigongyun.pdf 仅用于核对目标；未在项目中实现的内容不纳入本设计"),
    ]
    for i, (label, value) in enumerate(rows):
        for j, text in enumerate((label, value)):
            cell = meta.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(text)
            set_run_font(r, size=10.5, color=INK if j else DARK_BLUE, bold=(j == 0))
            if j == 0:
                shade_cell(cell, LIGHT_BLUE)
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run("目录")
    set_run_font(r, size=14, color=BLUE, bold=True)
    add_toc(doc)
    doc.add_page_break()


def clean_inline(text: str) -> str:
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = text.replace("**", "")
    return text.strip()


def add_text_paragraph(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.10
    pieces = re.split(r"(`[^`]+`)", text)
    for piece in pieces:
        if not piece:
            continue
        if piece.startswith("`") and piece.endswith("`"):
            r = p.add_run(piece[1:-1])
            set_run_font(r, name="Consolas", size=10.5, color=DARK_BLUE)
        else:
            r = p.add_run(piece.replace("**", ""))
            set_run_font(r, size=11, color="222222")
    return p


def add_markdown_table(doc, lines):
    rows = []
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        cells = [clean_inline(x) for x in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r"[-: ]+", c or "-") for c in cells):
            continue
        rows.append(cells)
    if not rows:
        return
    cols = max(len(row) for row in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    widths = [max(900, TABLE_WIDTH_DXA // cols) for _ in range(cols)]
    widths[-1] += TABLE_WIDTH_DXA - sum(widths)
    set_table_geometry(table, widths)
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            value = row[j] if j < len(row) else ""
            r = p.add_run(value)
            set_run_font(r, size=9.2 if i else 9.4, color=INK if i == 0 else "344054", bold=(i == 0))
            if i == 0:
                shade_cell(cell, LIGHT_GRAY)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def build():
    make_architecture_image()
    text = MARKDOWN.read_text(encoding="utf-8")
    lines = text.splitlines()
    doc = Document()
    style_document(doc)
    add_title_page(doc)

    i = 0
    inserted_architecture = False
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if line.startswith("|"):
            start = i
            while i < len(lines) and lines[i].strip().startswith("|"):
                i += 1
            add_markdown_table(doc, lines[start:i])
            continue
        if line.startswith("### "):
            heading = clean_inline(line[4:])
            p = doc.add_paragraph(heading, style="Heading 3")
            if heading.startswith("2.1") and not inserted_architecture:
                pic = doc.add_paragraph()
                pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
                pic.paragraph_format.space_after = Pt(10)
                pic.add_run().add_picture(str(ARCHITECTURE_IMAGE), width=Inches(6.45))
                cap = doc.add_paragraph("图 1  当前项目真实实现架构与数据流", style=None)
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.paragraph_format.space_after = Pt(8)
                for r in cap.runs:
                    set_run_font(r, size=9, color=MUTED, italic=True)
                inserted_architecture = True
        elif line.startswith("## "):
            doc.add_paragraph(clean_inline(line[3:]), style="Heading 1")
        elif line.startswith("# "):
            pass
        elif line.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.left_indent = Inches(0.5)
            p.paragraph_format.first_line_indent = Inches(-0.25)
            p.paragraph_format.space_after = Pt(8)
            r = p.add_run(clean_inline(line[2:]))
            set_run_font(r, size=11, color="222222")
        else:
            add_text_paragraph(doc, line)
        i += 1

    doc.core_properties.title = "慧工云低压成套电气智能 BOM 与报价系统设计文档"
    doc.core_properties.subject = "当前 feature/final 分支真实实现"
    doc.core_properties.author = "慧工云项目组"
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
