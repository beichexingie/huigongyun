from __future__ import annotations

import csv
import json
import re
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from core.models import CabinetBom, BomItem, bom_item_to_bom_dict, bom_result_to_dict, cabinet_to_bom_dict


class ProjectSourceAnalysisError(ValueError):
    pass


class ProjectSourceAnalysisService:
    """Build independent source facts and a non-destructive BOM comparison."""

    HEADER_ALIASES = {
        "cabinetNo": ("柜号", "柜体编号", "panel", "cabinet"),
        "equipmentNo": ("设备编号", "设备位号", "设备位号", "equipment tag", "tag"),
        "circuitNo": ("回路号", "回路编号", "回路", "circuit"),
        "componentNo": ("元件编号", "器件编号", "序号", "编号", "item no", "no"),
        "materialName": ("物料名称", "元件名称", "设备名称", "名称", "物料", "material", "description"),
        "model": ("型号", "规格型号", "model", "type"),
        "specification": ("规格", "参数", "额定参数", "功率", "额定电压", "额定电流", "specification", "rating"),
        "brand": ("品牌", "厂家", "制造商", "brand", "manufacturer"),
        "quantity": ("数量", "数目", "qty", "quantity"),
        "unit": ("单位", "unit"),
        "remark": ("备注", "说明", "remark", "note"),
    }
    CONSTRAINT_TERMS = {
        "brand_required": ("品牌", "采用", "指定", "brand"),
        "model_required": ("型号", "选型", "model"),
        "rating_required": ("额定", "电流", "电压", "功率", "rating"),
        "protection_required": ("防护等级", "IP\d", "防护"),
        "scope_required": ("供货范围", "报价范围", "必须报价", "供货"),
        "scope_excluded": ("不报价", "不含", "排除", "不包括"),
        "material_required": ("铜排", "母排", "柜体材质", "材质"),
        "communication_required": ("通讯", "通信", "modbus", "以太网"),
    }

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.output_root = self.root / ".huigongyun_data" / "project_runs"

    def analyze(
        self,
        project: str,
        persist: bool = False,
        audit_dir: Path | None = None,
    ) -> dict[str, Any]:
        project_dir = self._project_dir(project)
        if project_dir is None:
            raise ProjectSourceAnalysisError("项目不存在")
        input_dir = project_dir / "输入资料"
        search_root = input_dir if input_dir.is_dir() else project_dir
        excel_rows: list[dict[str, Any]] = []
        excel_auxiliary_rows: list[dict[str, Any]] = []
        constraints: list[dict[str, Any]] = []
        source_files: list[dict[str, Any]] = []
        warnings: list[str] = []
        for path in sorted(search_root.iterdir()):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix in {".xlsx", ".xlsm"}:
                rows, file_warnings = self._parse_excel(path, project_dir)
                bom_rows = [row for row in rows if row.get("category") == "cabinet_schedule"]
                auxiliary_rows = [row for row in rows if row.get("category") != "cabinet_schedule"]
                excel_rows.extend(bom_rows)
                excel_auxiliary_rows.extend(auxiliary_rows)
                warnings.extend(file_warnings)
                source_files.append({
                    "file": path.name,
                    "type": "excel",
                    "category": "cabinet_schedule" if bom_rows else "auxiliary",
                    "bomEligible": bool(bom_rows),
                    "rowCount": len(rows),
                    "bomRowCount": len(bom_rows),
                    "auxiliaryRowCount": len(auxiliary_rows),
                })
            elif suffix in {".docx", ".txt", ".csv"}:
                text = self._read_text_source(path)
                file_constraints = (
                    [self._full_text_constraint(text, path.name)]
                    if suffix == ".docx" and text.strip()
                    else self._extract_constraints(text, path.name)
                )
                constraints.extend(file_constraints)
                source_files.append({"file": path.name, "type": suffix[1:], "constraintCount": len(file_constraints), "textLength": len(text)})
            elif suffix == ".doc":
                warnings.append(f"暂不直接解析旧式 DOC：{path.name}，请转换为 DOCX。")
                source_files.append({"file": path.name, "type": "doc", "status": "conversion_required"})

        cad = self._load_cad_regions(project)
        excel_bom = self.excel_items(excel_rows)
        excel_cabinets = self.excel_cabinets(excel_rows)
        excel_auxiliary_constraints = self._build_excel_auxiliary_constraints(excel_auxiliary_rows)
        drawing_bom = self._cad_bom_candidates(cad)
        comparison = self._compare(excel_rows, drawing_bom)
        result = {
            "project": project,
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "phase": "independent_sources_and_alignment",
            "sourceFiles": source_files,
            "excelBom": bom_result_to_dict(excel_cabinets, excel_bom),
            "excelSourceRows": excel_rows,
            "excelAuxiliaryRows": excel_auxiliary_rows,
            "excelAuxiliaryConstraints": excel_auxiliary_constraints,
            "constraints": constraints,
            "drawingBom": drawing_bom,
            "comparison": comparison,
            "availability": {
                "excelBom": bool(excel_bom),
                "constraints": bool(constraints),
                "cadRegions": bool(cad.get("validRegionCount")),
                "drawingBom": bool(drawing_bom),
            },
            "warnings": warnings,
        }
        if persist:
            target = self.output_root / self._safe_name(project)
            self._write_audit_files(target, result)
            result["outputPath"] = str(target)
        if audit_dir is not None:
            self._write_audit_files(audit_dir, result)
            result["outputPath"] = str(audit_dir)
        return result

    @staticmethod
    def _write_audit_files(directory: Path, result: dict[str, Any]) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        for legacy_name in ("excel_bom_items.json", "excel_cabinets.json"):
            legacy_path = directory / legacy_name
            if legacy_path.is_file():
                legacy_path.unlink()
        files = {
            "source_files.json": result.get("sourceFiles", []),
            "excel_source_rows.json": result.get("excelSourceRows", []),
            "excel_bom.json": result.get("excelBom", {}),
            "excel_auxiliary_rows.json": result.get("excelAuxiliaryRows", []),
            "excel_auxiliary_constraints.json": result.get("excelAuxiliaryConstraints", []),
            "text_constraints.json": result.get("constraints", []),
        }
        for name, value in files.items():
            (directory / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )

    @staticmethod
    def load_snapshot(directory: Path) -> dict[str, Any]:
        """Rebuild the source snapshot from the compact per-source artifacts."""
        def read(name: str, default: Any) -> Any:
            path = directory / name
            if not path.is_file():
                return default
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                return default

        source_files = read("source_files.json", [])
        excel_source_rows = read("excel_source_rows.json", [])
        excel_bom_payload = read("excel_bom.json", {})
        if not isinstance(excel_bom_payload, dict):
            excel_bom_payload = {
                "items": read("excel_bom_items.json", []),
                "cabinets": read("excel_cabinets.json", []),
            }
        auxiliary_rows = read("excel_auxiliary_rows.json", [])
        auxiliary_constraints = read("excel_auxiliary_constraints.json", [])
        constraints = read("text_constraints.json", [])
        return {
            "sourceFiles": source_files if isinstance(source_files, list) else [],
            "excelSourceRows": excel_source_rows if isinstance(excel_source_rows, list) else [],
            "excelBom": excel_bom_payload,
            "excelCabinets": excel_bom_payload.get("cabinets", []),
            "excelAuxiliaryRows": auxiliary_rows if isinstance(auxiliary_rows, list) else [],
            "excelAuxiliaryConstraints": auxiliary_constraints if isinstance(auxiliary_constraints, list) else [],
            "constraints": constraints if isinstance(constraints, list) else [],
            "drawingBom": [],
            "comparison": {},
        }

    def excel_items(self, rows: list[dict[str, Any]]) -> list[BomItem]:
        """Map parsed Excel rows onto the project's existing BomItem schema."""
        items: list[BomItem] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            material_name = self._clean(row.get("materialName") or row.get("model") or row.get("specification"))
            if not material_name:
                continue
            model = self._clean(row.get("model"))
            specification = self._clean(row.get("specification"))
            if model and specification and self._normalize(model) not in self._normalize(specification):
                specification = f"{model}；{specification}"
            elif model and not specification:
                specification = model
            evidence_parts = [
                f"Excel：{row.get('file') or '未知文件'}",
                f"工作表：{row.get('sheet') or '-'}",
                f"行：{row.get('row') or '-'}",
            ]
            remark = self._clean(row.get("remark"))
            if remark:
                evidence_parts.append(f"备注：{remark}")
            quantity = row.get("quantity")
            try:
                quantity_value = float(quantity) if quantity not in {None, ""} else None
            except (TypeError, ValueError):
                quantity_value = None
            missing_core = not specification or quantity_value is None
            items.append(BomItem(
                item_id=uuid.uuid4().hex[:10],
                cabinet_no=self._clean(row.get("cabinetNo")) or "待确认柜号",
                material_name=material_name,
                specification=specification or None,
                unit=self._clean(row.get("unit")) or "项",
                quantity=quantity_value,
                brand=self._clean(row.get("brand")) or None,
                source_type="excel_direct",
                evidence="；".join(evidence_parts),
                confidence=0.98 if not missing_core else 0.86,
                needs_confirmation=missing_core,
                selection_source="input",
            ))
        return items

    def _parse_excel(self, path: Path, project_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
        try:
            import openpyxl
        except ImportError as exc:
            return [], [f"缺少 openpyxl，无法解析：{path.name}"]
        items: list[dict[str, Any]] = []
        warnings: list[str] = []
        try:
            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
        except Exception as exc:
            return [], [f"Excel 读取失败：{path.name}：{exc}"]
        for sheet in workbook.worksheets:
            all_rows = [tuple(row) for row in sheet.iter_rows(values_only=True)]
            if self._looks_like_cabinet_block_sheet(all_rows):
                block_rows, block_warnings = self._parse_cabinet_blocks(all_rows, path, sheet.title)
                items.extend(block_rows)
                warnings.extend(block_warnings)
                continue
            header_row: list[str] | None = None
            header_index = 0
            for index, values in enumerate(all_rows[:50], 1):
                candidate = [self._clean(value) for value in values]
                if self._is_header_row(candidate):
                    header_row, header_index = candidate, index
                    break
            if not header_row:
                warnings.append(f"未找到可靠表头：{path.name} / {sheet.title}")
                continue
            field_map = self._map_headers(header_row)
            for row_index, row in enumerate(all_rows[header_index:], header_index + 1):
                values = list(row)
                if not any(self._clean(value) for value in values):
                    continue
                item = {key: self._clean(values[index]) if index < len(values) else "" for key, index in field_map.items()}
                if not item.get("materialName") and not item.get("model") and not item.get("specification"):
                    continue
                if self._is_excel_heading_row(values, item, header_row):
                    continue
                item.update({
                    "source": "excel",
                    "category": "auxiliary",
                    "file": path.name,
                    "sheet": sheet.title,
                    "row": row_index,
                    "cells": f"A{row_index}:{self._column_letter(len(values))}{row_index}",
                    "headers": header_row,
                    "rawValues": [self._clean(value) for value in values],
                    "quantity": self._number_or_none(item.get("quantity")),
                })
                item["sourceKey"] = self._source_key(item)
                items.append(item)
        return items, warnings

    @staticmethod
    def _build_excel_auxiliary_constraints(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        constraints: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            constraints.append({
                "constraintType": "excel_auxiliary",
                "scope": "equipment_parameter_reference",
                "value": {
                    "equipmentNo": row.get("equipmentNo") or None,
                    "materialName": row.get("materialName") or None,
                    "cabinetNo": None,
                    "headers": row.get("headers") or [],
                    "values": row.get("rawValues") or [],
                },
                "source": {
                    "file": row.get("file"),
                    "sheet": row.get("sheet"),
                    "row": row.get("row"),
                    "cells": row.get("cells"),
                },
                "priority": "supporting",
                "usage": "只能用于与已有 BOM/CAD/DOCX 设备进行参数校验、补充或冲突识别，不得单独创建柜体 BOM 项。",
            })
        return constraints

    @classmethod
    def _looks_like_cabinet_block_sheet(cls, rows: list[tuple[Any, ...]]) -> bool:
        labels = {cls._clean(row[0]) for row in rows[:40] if row}
        return "设备编号" in labels and any("柜号" in cls._clean(row[0]) for row in rows[:40] if row)

    def _parse_cabinet_blocks(
        self,
        rows: list[tuple[Any, ...]],
        path: Path,
        sheet_name: str,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        items: list[dict[str, Any]] = []
        warnings: list[str] = []
        current: dict[str, Any] = {}
        header_index: int | None = None
        field_map: dict[str, int] = {}
        for row_index, row in enumerate(rows, 1):
            values = [self._clean(value) for value in row]
            first = values[0] if values else ""
            if first == "设备编号":
                current = {
                    "equipmentNo": self._clean(values[1] if len(values) > 1 else ""),
                    "cabinetNo": "",
                    "cabinetType": self._value_after_label(values, "柜型"),
                    "dimensions": "",
                    "cabinetQuantity": None,
                }
                header_index = None
                continue
            if first == "外形尺寸":
                dimensions, cabinet_quantity = self._dimensions_and_quantity(values)
                current["dimensions"] = dimensions
                current["cabinetQuantity"] = cabinet_quantity
                continue
            if first == "柜型":
                current["cabinetType"] = self._value_after_label(values, "柜型")
                continue
            if first == "柜号" and "元器件名称" in values:
                field_map = self._map_headers(values)
                header_index = row_index
                continue
            if header_index is None or not any(values):
                continue
            if self._is_excel_heading_row(values, {}, values):
                continue
            item = {
                key: self._clean(values[index]) if index < len(values) else ""
                for key, index in field_map.items()
            }
            if not item.get("materialName") and not item.get("model"):
                continue
            item["cabinetNo"] = self._clean(values[0]) or current.get("cabinetNo", "")
            item.update({
                "equipmentNo": current.get("equipmentNo", ""),
                "cabinetType": current.get("cabinetType", ""),
                "dimensions": current.get("dimensions", ""),
                "cabinetQuantity": current.get("cabinetQuantity"),
                "source": "excel",
                "category": "cabinet_schedule",
                "file": path.name,
                "sheet": sheet_name,
                "row": row_index,
                "cells": f"A{row_index}:{self._column_letter(len(values))}{row_index}",
                "headers": [self._clean(value) for value in rows[header_index - 1]],
                "rawValues": values,
                "quantity": self._number_or_none(item.get("quantity")),
            })
            item["sourceKey"] = self._source_key(item)
            items.append(item)
        if not items:
            warnings.append(f"柜体明细表未提取到有效行：{path.name} / {sheet_name}")
        return items, warnings

    @classmethod
    def _is_excel_heading_row(cls, values: list[Any], item: dict[str, Any], headers: list[str]) -> bool:
        text = " ".join(cls._clean(value) for value in values if cls._clean(value))
        if cls._is_header_row([cls._clean(value) for value in values]):
            return True
        return text in {"柜型", "外形尺寸", "设备一览表", "EQUIPMENT LIST", "MCC（工艺部分）用电设备表", "Utility"}

    def _read_text_source(self, path: Path) -> str:
        if path.suffix.lower() == ".docx":
            try:
                with zipfile.ZipFile(path) as archive:
                    xml = archive.read("word/document.xml")
                root = ElementTree.fromstring(xml)
                values = [node.text or "" for node in root.iter() if node.tag.endswith("}t")]
                return "\n".join(value.strip() for value in values if value.strip())
            except (OSError, KeyError, ElementTree.ParseError):
                return ""
        if path.suffix.lower() == ".csv":
            for encoding in ("utf-8-sig", "utf-8", "gb18030"):
                try:
                    with path.open("r", encoding=encoding, newline="") as handle:
                        return "\n".join(",".join(row) for row in csv.reader(handle))
                except UnicodeDecodeError:
                    continue
            return ""
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return ""

    @staticmethod
    def _full_text_constraint(text: str, file_name: str) -> dict[str, Any]:
        return {
            "constraintId": f"{ProjectSourceAnalysisService._safe_name(file_name)}_full_text",
            "constraintType": "raw_document",
            "scope": "project",
            "value": text,
            "priority": "mandatory",
            "source": {"file": file_name, "location": "完整 DOCX 原文"},
        }

    def _extract_constraints(self, text: str, file_name: str) -> list[dict[str, Any]]:
        constraints = []
        for index, sentence in enumerate(re.split(r"[\n。；;]+", text), 1):
            sentence = sentence.strip()
            if not sentence:
                continue
            lowered = sentence.lower()
            matched = [kind for kind, terms in self.CONSTRAINT_TERMS.items() if any(re.search(term, lowered, re.IGNORECASE) for term in terms)]
            for kind in matched:
                constraints.append({
                    "constraintId": f"{self._safe_name(file_name)}_{index}_{kind}",
                    "constraintType": kind,
                    "scope": self._constraint_scope(sentence),
                    "value": sentence,
                    "priority": "mandatory" if any(word in sentence for word in ("必须", "不得", "不低于", "应采用")) else "recommended",
                    "source": {"file": file_name, "location": f"第{index}条"},
                })
        return constraints

    def _load_cad_regions(self, project: str) -> dict[str, Any]:
        project_root = self.root / ".huigongyun_data" / "project_runs" / self._safe_name(project)
        current_path = project_root / "current_run.json"
        if not current_path.is_file():
            current_path = project_root / "cad_runs" / "current_run.json"
        if not current_path.is_file():
            return {"validRegionCount": 0, "images": []}
        try:
            current = json.loads(current_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"validRegionCount": 0, "images": []}
        run_id = current.get("runId")
        summary_candidates = (
            project_root / str(run_id) / "cad-run" / "run_summary.json",
            project_root / "cad_runs" / str(run_id) / "run_summary.json",
            project_root / "audit_runs" / str(run_id) / "cad-run" / "run_summary.json",
        )
        summary_path = next((path for path in summary_candidates if path.is_file()), summary_candidates[0])
        if not summary_path.is_file():
            return {"validRegionCount": 0, "images": [], "runId": run_id}
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"validRegionCount": 0, "images": [], "runId": run_id}
        images = summary.get("images", []) if isinstance(summary, dict) else []
        return {"runId": run_id, "images": images if isinstance(images, list) else [], "validRegionCount": len(images) if isinstance(images, list) else 0}

    def _cad_bom_candidates(self, cad: dict[str, Any]) -> list[dict[str, Any]]:
        rows = []
        for image in cad.get("images", []):
            text = image.get("text", []) if isinstance(image, dict) else []
            searchable = " ".join(str(value) for value in text)
            if not any(term in searchable.lower() for term in ("柜", "断路器", "配电", "mccb", "mcb", "开关")):
                continue
            rows.append({
                "source": "cad_region",
                "imageId": image.get("imageId"),
                "cabinetNo": self._first_match(searchable, r"(?:柜号|柜)\s*([A-Za-z0-9一二三四五六七八九十_-]+)"),
                "materialName": searchable[:200],
                "model": "",
                "quantity": 1,
                "evidence": image.get("imageFile"),
                "sourceKey": self._source_key({"cabinetNo": "", "materialName": searchable, "model": ""}),
            })
        return rows

    def _compare(self, excel: list[dict[str, Any]], drawing: list[dict[str, Any]]) -> dict[str, Any]:
        drawing_by_key = {item["sourceKey"]: item for item in drawing}
        matched, excel_only, drawing_only = [], [], []
        used: set[str] = set()
        for item in excel:
            key = item["sourceKey"]
            counterpart = drawing_by_key.get(key)
            if counterpart:
                used.add(key)
                matched.append({"status": "matched", "excel": item, "drawing": counterpart})
            else:
                excel_only.append({"status": "excel_only", "excel": item})
        for item in drawing:
            if item["sourceKey"] not in used:
                drawing_only.append({"status": "drawing_only", "drawing": item})
        return {"matched": matched, "excelOnly": excel_only, "drawingOnly": drawing_only, "conflicts": [], "counts": {"matched": len(matched), "excelOnly": len(excel_only), "drawingOnly": len(drawing_only), "conflicts": 0}}

    @classmethod
    def _source_key(cls, item: dict[str, Any]) -> str:
        values = [item.get("cabinetNo"), item.get("circuitNo"), item.get("componentNo"), item.get("model"), item.get("materialName")]
        return "|".join(cls._normalize(value) for value in values if cls._normalize(value)) or "unknown"

    @staticmethod
    def _normalize(value: Any) -> str:
        return re.sub(r"\s+", "", str(value or "").lower()).replace("，", ",")

    @classmethod
    def _header_score(cls, headers: list[str]) -> int:
        return sum(1 for aliases in cls.HEADER_ALIASES.values() if any(any(alias.lower() in header.lower() for alias in aliases) for header in headers))

    @classmethod
    def _is_header_row(cls, headers: list[str]) -> bool:
        normalized = [header.lower() for header in headers if header]
        if not normalized:
            return False
        has_name = any(any(alias.lower() in header for alias in cls.HEADER_ALIASES["materialName"]) for header in normalized)
        has_detail = any(
            any(alias.lower() in header for alias in cls.HEADER_ALIASES[field])
            for field in ("model", "specification", "quantity", "unit", "brand")
            for header in normalized
        )
        return has_name and has_detail

    @classmethod
    def _map_headers(cls, headers: list[str]) -> dict[str, int]:
        result = {}
        for field, aliases in cls.HEADER_ALIASES.items():
            for index, header in enumerate(headers):
                if any(alias.lower() in header.lower() for alias in aliases):
                    result[field] = index
                    break
        return result

    def excel_cabinets(self, rows: list[dict[str, Any]]) -> list[CabinetBom]:
        grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            cabinet_no = self._clean(row.get("cabinetNo")) or "待确认柜号"
            cabinet_type = self._clean(row.get("cabinetType"))
            dimensions = self._clean(row.get("dimensions"))
            grouped.setdefault((cabinet_no, cabinet_type, dimensions), []).append(row)
        result: list[CabinetBom] = []
        for (cabinet_no, cabinet_type, dimensions), group in grouped.items():
            quantities = []
            for row in group:
                value = self._number_or_none(row.get("cabinetQuantity"))
                if value is not None:
                    quantities.append(value)
            distinct_quantities = {float(value) for value in quantities}
            evidence_rows = [
                f"Excel：{row.get('file') or '未知文件'} / {row.get('sheet') or '-'} / 行 {row.get('row') or '-'}"
                for row in group
            ]
            result.append(CabinetBom(
                cabinet_id=f"excel_{self._normalize(cabinet_no) or 'unknown'}",
                cabinet_no=cabinet_no,
                cabinet_name=None,
                cabinet_type=cabinet_type or None,
                cabinet_specification=dimensions or None,
                cabinet_quantity=quantities[0] if quantities else None,
                unit="台",
                evidence="；".join(dict.fromkeys(evidence_rows)),
                needs_confirmation=not bool(quantities) or len(distinct_quantities) > 1,
            ))
        return result

    @staticmethod
    def _clean(value: Any) -> str:
        return str(value).strip() if value is not None else ""

    @staticmethod
    def _number(value: Any, default: float = 0) -> float:
        match = re.search(r"-?\d+(?:\.\d+)?", str(value or ""))
        return float(match.group()) if match else default

    @staticmethod
    def _number_or_none(value: Any) -> float | None:
        match = re.search(r"-?\d+(?:\.\d+)?", str(value or ""))
        return float(match.group()) if match else None

    @classmethod
    def _value_after_label(cls, values: list[str], label: str) -> str:
        try:
            index = values.index(label)
        except ValueError:
            return ""
        return cls._clean(values[index + 1]) if index + 1 < len(values) else ""

    @classmethod
    def _dimensions_and_quantity(cls, values: list[str]) -> tuple[str, str]:
        raw = " ".join(cls._clean(value) for value in values[1:] if cls._clean(value))
        match = re.search(r"数量\s*[:：]?\s*(\d+(?:\.\d+)?)", raw, flags=re.IGNORECASE)
        if match:
            dimensions = raw[:match.start()].strip(" ，,;；")
            return dimensions, match.group(1)
        return raw, cls._value_after_label(values, "数量")

    @staticmethod
    def _column_letter(number: int) -> str:
        result = ""
        while number:
            number, remainder = divmod(number - 1, 26)
            result = chr(65 + remainder) + result
        return result or "A"

    @staticmethod
    def _constraint_scope(text: str) -> str:
        for token in ("主断路器", "柜体", "母排", "回路", "元件", "报价"):
            if token in text:
                return token
        return "project"

    @staticmethod
    def _first_match(text: str, pattern: str) -> str:
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1) if match else ""

    def _project_dir(self, project: str) -> Path | None:
        path = (self.root / project).resolve()
        try:
            path.relative_to(self.root)
        except ValueError:
            return None
        return path if path.is_dir() else None

    @staticmethod
    def _safe_name(value: str) -> str:
        return re.sub(r"[<>:\"/\\|?*]", "_", value.strip()) or "project"
