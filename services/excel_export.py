from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Side, Border
from openpyxl.utils import get_column_letter

from core.models import BomItem, cabinet_display_name, cabinet_identity_key
from pipeline.cabinet_pipeline import CabinetResult
from services.cabinet_view_service import build_cabinet_views


BOM_HEADERS = [
    "柜号", "柜体名称", "柜型", "柜体规格", "物料名称", "规格型号", "单位", "数量", "品牌",
    "证据", "单价(元)", "金额(元)", "价格类型", "价格来源", "报价日期",
]
TITLE_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FILL = PatternFill("solid", fgColor="D9EAF7")
THIN_BORDER = Border(bottom=Side(style="thin", color="B7C9D6"))


def _display_brand(value: str | None) -> str:
    text = str(value or "").strip()
    if not text or any(token in text for token in (
        "国产通用件", "成套柜厂家", "柜体厂家自制", "预算默认厂商",
        "默认厂商", "预算厂商", "通用厂商", "未确定", "未指定", "候选",
    )):
        return "施耐德电气"
    # Keep the Excel display sane even when a legacy report stored model text
    # in the brand column.
    for model_token in (
        "PrismaSeT P", "Linergy BS", "Linergy N", "Linergy PE",
        "NSX160F", "NSX160N Mic2.2", "NSX250N Mic2.2",
        "NSX100F", "NSX100N Mic2.2", "ATMT25 H1",
        "PM5350", "PM2100", "UK5N", "BVR",
    ):
        if model_token.casefold() in text.casefold():
            if "菲尼克斯" in text or model_token.casefold() in {"uk5n"}:
                return "菲尼克斯电气"
            if "远东" in text or model_token.casefold() == "bvr":
                return "远东电缆"
            if model_token.casefold() in {"watsgb-160/4p"}:
                return "施耐德万高"
            return "施耐德电气"
    return text


def _display_specification(value: str | None, material_name: str = "") -> str:
    text = str(value or "").strip()
    if not text or any(token in text for token in (
        "未确定", "未指定", "候选", "国产通用件", "成套柜厂家",
        "柜体厂家自制", "预算默认厂商", "默认厂商", "预算厂商", "通用厂商",
    )):
        name = str(material_name or "")
        if any(token in name for token in ("柜体", "配电屏", "配电柜", "机架", "机柜")):
            return "PrismaSeT P金属框架成套柜体（按图纸尺寸定制）"
        if any(token in name for token in ("母排", "母线", "铜排")):
            return "Linergy BS T2紫铜母排系统（截面按额定电流核定）"
        if any(token in name for token in ("端子", "端板", "线号", "标签", "标记")):
            return "UK5N接线端子及标记条（规格按导线核定）"
        if any(token in name for token in ("导线", "电缆", "接地连接", "编织带")):
            return "BVR-450/750V铜芯软线及接地连接件（截面按回路核定）"
        return "PrismaSeT P柜内通用附件（规格按图纸和规范核定）"
    return text


def _safe_sheet_name(value: str, existing: set[str]) -> str:
    base = "".join("_" if char in r'[]:*?/\\' else char for char in value).strip() or "未命名柜体"
    base = base[:31]
    candidate = base
    suffix = 2
    while candidate in existing:
        tail = f"_{suffix}"
        candidate = f"{base[:31 - len(tail)]}{tail}"
        suffix += 1
    existing.add(candidate)
    return candidate


def _append_bom_rows(sheet, cabinet_name: str, cabinet_no: str, items: list[BomItem]) -> float:
    per_cabinet_total = 0.0
    for item in items:
        item_amount = None
        if item.unit_price is not None and isinstance(item.quantity, (int, float)):
            item_amount = round(float(item.unit_price) * float(item.quantity), 2)
            per_cabinet_total += item_amount
        sheet.append([
            item.cabinet_no or cabinet_no,
            item.cabinet_name or cabinet_name,
            item.cabinet_type,
            item.cabinet_specification,
            item.material_name,
            _display_specification(item.specification, item.material_name),
            item.unit,
            item.quantity,
            item.brand,
            item.evidence,
            item.unit_price,
            item_amount,
            item.price_type,
            item.price_source,
            item.price_observed_at,
        ])
    return round(per_cabinet_total, 2)


def _append_cabinet_total(sheet, total: float) -> None:
    row = sheet.max_row + 2
    sheet.cell(row, 1, "单台柜体 BOM 总价")
    sheet.cell(row, 12, total)
    sheet.cell(row, 1).font = Font(bold=True)
    sheet.cell(row, 12).font = Font(bold=True)
    sheet.cell(row, 12).number_format = '#,##0.00'


def _add_project_summary_sheet(workbook: Workbook, project: str, results: list[CabinetResult], quote: dict | None) -> None:
    sheet = workbook.active
    sheet.title = "项目汇总"
    headers = ["柜体标识", "柜体名称", "柜体型号", "柜体规格", "柜体数量(台)", "单台柜体报价(元)", "柜体总价(元)", "状态"]
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    sheet["A1"] = f"项目整柜报价汇总 - {project}"
    sheet["A1"].fill = TITLE_FILL
    sheet["A1"].font = Font(color="FFFFFF", bold=True, size=14)
    sheet.append([])
    sheet.append(headers)
    summary_rows = quote.get("cabinet_summaries", []) if isinstance(quote, dict) else []
    summary_by_id = {
        str(row.get("cabinet_id")): row
        for row in summary_rows
        if isinstance(row, dict) and row.get("cabinet_id")
    }
    summary_by_key = {
        cabinet_identity_key(row.get("cabinet_no"), row.get("cabinet_name"), row.get("cabinet_id")): row
        for row in summary_rows
        if isinstance(row, dict)
    }
    project_total = 0.0
    has_pending = False
    for result in results:
        result_id = str(getattr(result, "cabinet_id", None) or "")
        summary = summary_by_id.get(result_id) or summary_by_key.get(
            cabinet_identity_key(result.cabinet_no, result.cabinet_name, result_id),
            {},
        )
        display_name = cabinet_display_name(result.cabinet_no, result.cabinet_name)
        cabinet_name = result.cabinet_name if result.cabinet_name and result.cabinet_name != "待确认柜号" else display_name
        cabinet_type = result.cabinet_type or summary.get("cabinet_type")
        cabinet_specification = result.cabinet_specification or summary.get("cabinet_specification")
        cabinet_quantity = result.cabinet_quantity if result.cabinet_quantity is not None else summary.get("cabinet_quantity")
        unit_price = summary.get("unit_price")
        total_price = summary.get("total_price")
        pending = bool(summary.get("needs_confirmation", False))
        if isinstance(total_price, (int, float)):
            project_total += float(total_price)
        else:
            has_pending = True
        sheet.append([
            display_name,
            cabinet_name,
            cabinet_type,
            cabinet_specification,
            cabinet_quantity,
            "待确认" if unit_price is None else unit_price,
            "待确认" if total_price is None else total_price,
            "待确认" if pending else "已完成",
        ])
    total_row = sheet.max_row + 2
    sheet.cell(total_row, 1, "项目整柜报价合计")
    sheet.cell(total_row, 7, None if has_pending else round(project_total, 2))
    sheet.cell(total_row, 1).font = Font(bold=True)
    sheet.cell(total_row, 7).font = Font(bold=True)
    for cell in sheet[3]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for index in (6, 7):
            row[index - 1].number_format = '#,##0.00'
    for index, width in enumerate([18, 24, 18, 32, 16, 18, 18, 12], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:H{max(3, total_row - 2)}"


def _style_bom_sheet(sheet, title: str) -> None:
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(BOM_HEADERS))
    sheet["A1"] = title
    sheet["A1"].fill = TITLE_FILL
    sheet["A1"].font = Font(color="FFFFFF", bold=True, size=14)
    sheet["A1"].alignment = Alignment(horizontal="left", vertical="center")
    sheet.append([])
    sheet.append(BOM_HEADERS)
    for cell in sheet[3]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for index in (11, 12):
            row[index - 1].number_format = '#,##0.00'
    widths = [18, 22, 16, 28, 22, 38, 10, 10, 16, 68, 14, 16, 18, 28, 14]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:{get_column_letter(len(BOM_HEADERS))}{max(sheet.max_row, 3)}"


def _add_summary_sheet(workbook: Workbook, items: list[BomItem]) -> None:
    sheet = workbook.create_sheet("材料汇总")
    headers = ["物料名称", "规格型号", "单位", "来源类型", "数量合计", "数量待确认", "待人工确认"]
    sheet.merge_cells("A1:G1")
    sheet["A1"] = "项目材料汇总（按名称、规格、单位、来源类型）"
    sheet["A1"].fill = TITLE_FILL
    sheet["A1"].font = Font(color="FFFFFF", bold=True, size=14)
    sheet.append([])
    sheet.append(headers)
    grouped: dict[tuple[str, str | None, str, str], dict[str, object]] = {}
    for item in items:
        key = (item.material_name, item.specification, item.unit, item.source_type)
        value = grouped.setdefault(key, {"quantity": 0, "unknown": False, "confirmation": False})
        if isinstance(item.quantity, (int, float)):
            value["quantity"] = float(value["quantity"]) + item.quantity
        else:
            value["unknown"] = True
        value["confirmation"] = bool(value["confirmation"]) or item.needs_confirmation
    for key, value in sorted(grouped.items(), key=lambda entry: tuple(str(part or "") for part in entry[0])):
        sheet.append([
            key[0], key[1], key[2], key[3],
            "" if value["unknown"] else value["quantity"],
            "是" if value["unknown"] else "否",
            "是" if value["confirmation"] else "否",
        ])
    for cell in sheet[3]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for index, width in enumerate([24, 40, 10, 18, 12, 14, 14], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:G{max(sheet.max_row, 3)}"


def _add_quote_sheet(workbook: Workbook, quote: dict | None) -> None:
    if not quote:
        return
    sheet = workbook.create_sheet("报价汇总")
    headers = ["柜号", "物料名称", "规格型号", "品牌", "单位", "数量", "单价(元)", "金额(元)", "价格类型", "价格来源", "待人工确认"]
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    sheet["A1"] = "项目预算报价（表价/人工覆盖/模型估算均单独标记）"
    sheet["A1"].fill = TITLE_FILL
    sheet["A1"].font = Font(color="FFFFFF", bold=True, size=14)
    sheet.append([])
    sheet.append(headers)
    for cell in sheet[3]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    for line in quote.get("lines", []):
        sheet.append([
            line.get("cabinet_no"), line.get("material_name"), _display_specification(line.get("specification"), line.get("material_name")), _display_brand(line.get("brand")),
            line.get("unit"), line.get("quantity"), line.get("unit_price"), line.get("amount"),
            line.get("price_type"), line.get("price_source"), "是" if line.get("needs_confirmation") else "否",
        ])
    total_row = sheet.max_row + 2
    sheet.cell(total_row, 1, "可计价小计（含估算价）")
    sheet.cell(total_row, 8, quote.get("subtotal_known_or_estimated"))
    sheet.cell(total_row + 1, 1, "可作为正式合价")
    sheet.cell(total_row + 1, 8, quote.get("total"))
    sheet.cell(total_row + 2, 1, "待确认行数")
    sheet.cell(total_row + 2, 8, quote.get("pending_line_count"))
    sheet.cell(total_row + 3, 1, "估算价格行数")
    sheet.cell(total_row + 3, 8, quote.get("estimated_line_count"))
    extras = quote.get("extra_costs") if isinstance(quote.get("extra_costs"), dict) else {}
    extra_rows = [
        ("人工费", extras.get("labor", 0)),
        ("运费", extras.get("freight", 0)),
        ("包装费", extras.get("packaging", 0)),
        ("调试费", extras.get("commissioning", 0)),
        ("附加费用合计", quote.get("extra_cost_total", sum(float(extras.get(k, 0) or 0) for k in ("labor", "freight", "packaging", "commissioning")))),
    ]
    for offset, (label, value) in enumerate(extra_rows, start=4):
        sheet.cell(total_row + offset, 1, label)
        sheet.cell(total_row + offset, 8, value)
    sheet.cell(total_row + 9, 1, "折扣系数")
    sheet.cell(total_row + 9, 8, quote.get("discount_factor", 1.0))
    sheet.cell(total_row + 10, 1, "最终报价（含附加费用）")
    sheet.cell(total_row + 10, 8, quote.get("total"))
    sheet.cell(total_row + 12, 1, quote.get("notice"))
    sheet.merge_cells(start_row=total_row + 12, start_column=1, end_row=total_row + 12, end_column=len(headers))
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for index in (7, 8):
            row[index - 1].number_format = '#,##0.00'
    for index, width in enumerate([18, 24, 38, 16, 10, 10, 14, 16, 18, 30, 14], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:{get_column_letter(len(headers))}{max(3, total_row - 2)}"


def _add_cabinet_summary_sheet(
    workbook: Workbook,
    results: list[CabinetResult],
    project_input_context: str = "",
) -> None:
    """Show physical cabinet/region counts and their evidence source."""
    sheet = workbook.create_sheet("柜体汇总")
    headers = ["柜体类别", "数量", "数量来源", "采购范围", "图纸/输入依据", "说明"]
    sheet.merge_cells("A1:F1")
    sheet["A1"] = "项目柜体/区域汇总（不从参考报价倒推数量）"
    sheet["A1"].fill = TITLE_FILL
    sheet["A1"].font = Font(color="FFFFFF", bold=True, size=14)
    sheet.append([])
    sheet.append(headers)
    for cell in sheet[3]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER

    explicit = {}
    for line in (project_input_context or "").splitlines():
        import re
        match = re.search(r"([^|：:\r\n]{1,24}?(?:柜|屏|箱))\s*[×xX*]\s*(\d+(?:\.\d+)?)", line)
        if match:
            explicit[match.group(1).strip()] = float(match.group(2))

    grouped: dict[tuple[str, str], list[CabinetResult]] = {}
    for result in results:
        grouped.setdefault(
            cabinet_identity_key(result.cabinet_no, result.cabinet_name, getattr(result, "cabinet_id", None)),
            [],
        ).append(result)
    for _, group in sorted(grouped.items(), key=lambda entry: cabinet_display_name(entry[1][0].cabinet_no, entry[1][0].cabinet_name)):
        name = cabinet_display_name(group[0].cabinet_no, group[0].cabinet_name)
        qty = explicit.get(name)
        source = "项目输入" if qty is not None else "图纸区域计数"
        if qty is None:
            qty = float(len(group))
        scopes = {item.procurement_scope for result in group for item in (result.bom or [])}
        scope = "改造" if scopes and scopes <= {"replacement", "addition"} else "新购/成套"
        evidence = "；".join(
            f"{item.cabinet_no}:{(item.raw_description or '')[:100]}"
            for item in group
        )
        note = (
            "数量来自当前图纸识别到的物理区域；参考报价中的其他工程数量未作为输入。"
            if source == "图纸区域计数"
            else "数量来自项目输入附件，优先于图纸区域计数。"
        )
        sheet.append([name, qty, source, scope, evidence, note])
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for index, width in enumerate([24, 12, 16, 16, 80, 44], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:F{max(sheet.max_row, 3)}"


def _export_cabinet_views(project: str, views: list[dict], output_path: Path) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "项目汇总"
    headers = ["柜体标识", "柜体名称", "柜体型号", "柜体规格", "柜体数量(台)", "单台柜体报价(元)", "柜体总价(元)", "状态"]
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    sheet["A1"] = f"项目整柜报价汇总 - {project}"
    sheet["A1"].fill = TITLE_FILL
    sheet["A1"].font = Font(color="FFFFFF", bold=True, size=14)
    sheet.append([])
    sheet.append(headers)
    project_total = 0.0
    for view in views:
        total_price = view.get("total_price")
        if isinstance(total_price, (int, float)):
            project_total += float(total_price)
        sheet.append([
            view.get("cabinet_label") or "待确认柜号",
            view.get("cabinet_name") or view.get("cabinet_label") or "待确认柜号",
            view.get("cabinet_type"),
            view.get("cabinet_specification"),
            view.get("cabinet_quantity"),
            "待确认" if view.get("unit_price") is None else view.get("unit_price"),
            "待确认" if total_price is None else total_price,
            "待确认" if view.get("needs_confirmation") else "已完成",
        ])
    total_row = sheet.max_row + 2
    sheet.cell(total_row, 1, "项目整柜报价合计")
    sheet.cell(total_row, 7, round(project_total, 2))
    sheet.cell(total_row, 1).font = Font(bold=True)
    sheet.cell(total_row, 7).font = Font(bold=True)
    for cell in sheet[3]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    for row in sheet.iter_rows(min_row=4, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for index in (6, 7):
            row[index - 1].number_format = '#,##0.00'
    for index, width in enumerate([20, 26, 18, 32, 16, 18, 18, 12], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:H{max(3, total_row - 2)}"

    existing_sheets = set(workbook.sheetnames)
    for view in views:
        label = str(view.get("cabinet_label") or "待确认柜号")
        cabinet_no = str(view.get("cabinet_no") or "待确认柜号")
        cabinet_name = str(view.get("cabinet_name") or label)
        cabinet_type = view.get("cabinet_type")
        cabinet_specification = view.get("cabinet_specification")
        bom_sheet = workbook.create_sheet(_safe_sheet_name(label, existing_sheets))
        _style_bom_sheet(bom_sheet, f"柜体 BOM - {label}")
        cabinet_total = 0.0
        for item in view.get("items", []):
            amount = item.get("amount")
            if isinstance(amount, (int, float)):
                cabinet_total += float(amount)
            bom_sheet.append([
                cabinet_no,
                cabinet_name,
                cabinet_type,
                cabinet_specification,
                item.get("material_name"),
                _display_specification(item.get("specification"), str(item.get("material_name") or "")),
                item.get("unit"),
                item.get("quantity"),
                item.get("brand"),
                item.get("evidence"),
                item.get("unit_price"),
                amount,
                item.get("price_type"),
                item.get("price_source"),
                item.get("price_observed_at"),
            ])
        _append_cabinet_total(bom_sheet, round(cabinet_total, 2))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)
    return output_path


def export_project_bom(
    project: str,
    results: list[CabinetResult] | list[dict],
    output_path: Path,
    quote: dict | None = None,
    project_input_context: str = "",
) -> Path:
    views = results if not results or isinstance(results[0], dict) else build_cabinet_views(results)
    return _export_cabinet_views(project, views, output_path)
