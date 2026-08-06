from __future__ import annotations

"""Read non-drawing project inputs into a compact, auditable model context.

The drawings are still the primary source for geometry and circuit topology.  This
module only exposes information that is explicitly present in companion xlsx/docx
files (component lists, configuration notes and equipment lists), so the model can
use those values before it consults the local knowledge base.
"""

import re
import zipfile
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree


MAX_CONTEXT_CHARS = 45_000
MAX_FILE_CONTEXT_CHARS = 14_000
MAX_ROWS_PER_SHEET = 180
MAX_CELL_CHARS = 180


def _clean(value: object) -> str:
    text = str(value or "").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()[:MAX_CELL_CHARS]


def _xlsx_lines(path: Path) -> list[str]:
    try:
        import openpyxl

        workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
    except Exception as exc:  # optional dependency or malformed workbook
        return [f"读取失败: {exc}"]
    lines: list[str] = []
    try:
        for sheet in workbook.worksheets:
            lines.append(f"[工作表: {sheet.title}]")
            for row_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                if row_index > MAX_ROWS_PER_SHEET:
                    lines.append("…(行数已截断)")
                    break
                values = [_clean(cell) for cell in row]
                while values and not values[-1]:
                    values.pop()
                if any(values):
                    lines.append(f"第{row_index}行: " + " | ".join(values))
    finally:
        workbook.close()
    return lines


def _docx_lines(path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
        root = ElementTree.fromstring(xml)
    except Exception as exc:
        return [f"读取失败: {exc}"]
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines: list[str] = []
    for paragraph in root.findall(".//w:p", ns):
        text = _clean("".join(node.text or "" for node in paragraph.findall(".//w:t", ns)))
        if text:
            lines.append(text)
    return lines[:MAX_ROWS_PER_SHEET * 4]


def _plain_lines(path: Path) -> list[str]:
    try:
        return [_clean(line) for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if _clean(line)]
    except Exception as exc:
        return [f"读取失败: {exc}"]


def _file_lines(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        return _xlsx_lines(path)
    if suffix == ".docx":
        return _docx_lines(path)
    if suffix in {".txt", ".csv", ".md"}:
        return _plain_lines(path)
    return []


def build_project_input_context(project_dir: Path) -> str:
    """Return explicit companion-file facts, with stable file/row provenance."""
    if not project_dir.is_dir():
        return "未找到项目输入目录。"
    blocks: list[str] = []
    candidates: Iterable[Path] = sorted(
        (
            path for path in project_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in {".xlsx", ".xlsm", ".docx", ".txt", ".csv", ".md"}
            and not any("参考输出" in part or part.startswith("~$") for part in path.parts)
        ),
        key=lambda path: ({".docx": 0, ".xlsx": 1, ".xlsm": 1}.get(path.suffix.lower(), 2), str(path)),
    )
    for path in candidates:
        lines = _file_lines(path)
        if not lines:
            continue
        relative = path.relative_to(project_dir).as_posix()
        body = "\n".join(lines)
        if len(body) > MAX_FILE_CONTEXT_CHARS:
            body = body[:MAX_FILE_CONTEXT_CHARS] + "\n…(该输入文件已截断)"
        blocks.append(f"===== 项目输入文件: {relative} =====\n" + body)
    context = "\n\n".join(blocks)
    if len(context) > MAX_CONTEXT_CHARS:
        context = context[:MAX_CONTEXT_CHARS] + "\n…(项目输入上下文已截断)"
    return context or "项目目录没有可读取的结构化输入附件；请以图纸内容为准。"
