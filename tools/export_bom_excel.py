from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Side, Border
from openpyxl.utils import get_column_letter


HEADERS = ["柜体名称", "柜号", "物料名称", "规格型号", "单位", "数量", "来源类型", "证据", "置信度", "待人工确认"]


def _cell_value(value: object) -> object:
    return "" if value is None else value


def _style_sheet(sheet) -> None:
    title_fill = PatternFill("solid", fgColor="1F4E78")
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    thin = Side(style="thin", color="B7C9D6")
    for cell in sheet[1]:
        cell.fill = title_fill
        cell.font = Font(color="FFFFFF", bold=True, size=14)
        cell.alignment = Alignment(horizontal="left", vertical="center")
    for cell in sheet[3]:
        cell.fill = header_fill
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=thin)
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:{get_column_letter(len(HEADERS))}{max(sheet.max_row, 3)}"


def _add_bom_sheet(workbook: Workbook, cabinet_no: str, cabinet_name: str, items: list[dict]) -> None:
    sheet = workbook.active
    sheet.title = "逐柜 BOM"
    sheet.merge_cells("A1:J1")
    sheet["A1"] = f"柜体 BOM - {cabinet_name}（{cabinet_no}）"
    sheet.append([])
    sheet.append(HEADERS)
    for item in items:
        sheet.append([
            cabinet_name,
            item.get("cabinet_no") or cabinet_no,
            item.get("material_name"),
            item.get("specification"),
            item.get("unit"),
            item.get("quantity"),
            item.get("source_type"),
            item.get("evidence"),
            item.get("confidence"),
            "是" if item.get("needs_confirmation") else "否",
        ])
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for cell in sheet["H"][3:]:
        if isinstance(cell.value, (int, float)):
            cell.number_format = "0%"
            cell.value = cell.value
    widths = [22, 18, 22, 38, 10, 10, 18, 68, 12, 14]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    _style_sheet(sheet)


def _add_summary_sheet(workbook: Workbook, items: list[dict]) -> None:
    sheet = workbook.create_sheet("材料汇总")
    sheet.merge_cells("A1:G1")
    sheet["A1"] = "材料汇总（按名称、规格、单位、来源类型汇总）"
    headers = ["物料名称", "规格型号", "单位", "来源类型", "数量合计", "数量待确认", "待人工确认"]
    sheet.append([])
    sheet.append(headers)
    grouped: dict[tuple, dict] = {}
    for item in items:
        key = (item.get("material_name"), item.get("specification"), item.get("unit"), item.get("source_type"))
        current = grouped.setdefault(key, {"quantity": 0, "unknown": False, "confirmation": False})
        quantity = item.get("quantity")
        if isinstance(quantity, (int, float)):
            current["quantity"] += quantity
        else:
            current["unknown"] = True
        current["confirmation"] = current["confirmation"] or bool(item.get("needs_confirmation"))
    for key, value in sorted(grouped.items()):
        sheet.append([
            _cell_value(key[0]), _cell_value(key[1]), _cell_value(key[2]), _cell_value(key[3]),
            value["quantity"] if not value["unknown"] else "",
            "是" if value["unknown"] else "否",
            "是" if value["confirmation"] else "否",
        ])
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    widths = [24, 40, 10, 18, 12, 14, 14]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    title_fill = PatternFill("solid", fgColor="1F4E78")
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    for cell in sheet[1]:
        cell.fill = title_fill
        cell.font = Font(color="FFFFFF", bold=True, size=14)
    for cell in sheet[3]:
        cell.fill = header_fill
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:G{max(sheet.max_row, 3)}"


def export_bom(json_path: Path, output_path: Path) -> Path:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    cabinet_no = str(data.get("cabinet_no") or "未命名柜体")
    cabinet_name = str(data.get("cabinet_name") or cabinet_no)
    items = data.get("items") if isinstance(data.get("items"), list) else []
    workbook = Workbook()
    _add_bom_sheet(workbook, cabinet_no, cabinet_name, items)
    _add_summary_sheet(workbook, items)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)
    return output_path


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python -m tools.export_bom_excel <bom.json> <output.xlsx>")
        return 2
    output = export_bom(Path(sys.argv[1]), Path(sys.argv[2]))
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
