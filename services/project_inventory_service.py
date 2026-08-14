from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from services.cad_file_quality_service import CadFileQualityService


ROLE_RULES = {
    ".pdf": "drawing_pdf",
    ".dwg": "drawing_cad",
    ".dxf": "drawing_cad",
    ".xlsx": "unknown_excel",
    ".xlsm": "unknown_excel",
    ".xls": "unknown_excel",
    ".docx": "technical_document",
    ".doc": "technical_document",
    ".txt": "supplementary_text",
    ".csv": "supplementary_table",
}


class ProjectInventoryService:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.output_root = self.root / ".huigongyun_data" / "project_runs"
        self.cad_quality_service = CadFileQualityService(self.root)

    def inspect(self, project: str, persist: bool = True) -> dict[str, Any]:
        project_dir = self._project_dir(project)
        if project_dir is None:
            raise ValueError("项目不存在")
        input_dir = project_dir / "输入资料"
        search_root = input_dir if input_dir.is_dir() else project_dir
        files = [self._inspect_file(path, project_dir) for path in sorted(search_root.iterdir()) if path.is_file()]
        files = [item for item in files if item]
        self._refine_excel_roles(files)
        available = {item["role"] for item in files}
        has_excel = any(item["fileType"] in {"xlsx", "xls", "xlsm"} for item in files)
        has_constraints = any(item["role"] in {"technical_document", "supplementary_text"} for item in files)
        has_pdf = "drawing_pdf" in available
        has_cad = "drawing_cad" in available
        strategy = self._choose_strategy(has_excel, has_constraints, has_pdf, has_cad)
        result = {
            "project": project,
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "inputDirectory": str(search_root),
            "files": files,
            "availability": {
                "excel": has_excel,
                "technicalConstraints": has_constraints,
                "pdf": has_pdf,
                "cad": has_cad,
            },
            "strategy": strategy,
            "phase": "inventory_only",
            "warnings": self._warnings(files, has_excel, has_pdf, has_cad),
        }
        if persist:
            target = self.output_root / self._safe_name(project) / "inventory.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            result["outputPath"] = str(target)
        return result

    def _inspect_file(self, path: Path, project_dir: Path) -> dict[str, Any] | None:
        suffix = path.suffix.lower()
        if suffix not in ROLE_RULES:
            return None
        role = ROLE_RULES[suffix]
        item: dict[str, Any] = {
            "fileId": f"{path.relative_to(project_dir).as_posix()}",
            "fileName": path.name,
            "relativePath": path.relative_to(project_dir).as_posix(),
            "fileType": suffix.lstrip("."),
            "role": role,
            "sizeBytes": path.stat().st_size,
            "modifiedAt": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
            "quality": "unknown",
            "parseStatus": "not_started",
            "metadata": {},
        }
        lowered = path.stem.lower()
        if suffix == ".pdf":
            item["quality"] = "large_candidate" if item["sizeBytes"] > 20 * 1024 * 1024 else "needs_check"
            item["metadata"] = self._pdf_metadata(path)
        elif suffix in {".dwg", ".dxf"}:
            item["quality"] = "not_processed"
            item["parseStatus"] = "not_started"
            item["metadata"] = {
                "conversionRequired": suffix == ".dwg",
                "cadStatus": "not_processed",
                "usable": False,
                "message": "尚未完成 CAD 转换和解析，暂不能判断文件是否可用",
            }
            dxf_path = path if suffix == ".dxf" else path.with_suffix(".dxf")
            quality = self.cad_quality_service.inspect_pair(
                path if suffix == ".dwg" else None,
                dxf_path,
                project=project_dir.name,
                drawing_name=dxf_path.name,
            )
            if quality["cadStatus"] != "not_processed" or quality["usable"]:
                item["quality"] = quality["quality"]
                item["parseStatus"] = "completed" if quality["usable"] else "failed"
                item["metadata"].update(quality)
        elif suffix in {".xlsx", ".xlsm", ".xls"}:
            item["metadata"] = self._excel_metadata(path)
        elif suffix in {".docx", ".doc"}:
            item["metadata"] = {"parser": "docx_xml" if suffix == ".docx" else "conversion_required"}
        elif suffix in {".txt", ".csv"}:
            item["metadata"] = {"encoding": self._detect_text_encoding(path)}
        if any(token in lowered for token in ("设备清单", "元件清单", "主元件", "equipment", "component")):
            item["role"] = "equipment_list"
        if any(token in lowered for token in ("价格", "报价", "price", "quote")) and suffix in {".xlsx", ".xlsm", ".xls", ".csv"}:
            item["role"] = "price_or_quote_table"
        if any(token in lowered for token in ("变更", "版本", "change", "revision")):
            item["role"] = "change_list" if suffix in {".xlsx", ".xlsm", ".xls", ".csv"} else item["role"]
        return item

    def _refine_excel_roles(self, files: list[dict[str, Any]]) -> None:
        for item in files:
            if item["role"] != "unknown_excel":
                continue
            sheets = item.get("metadata", {}).get("sheets", [])
            text = " ".join(str(sheet).lower() for sheet in sheets)
            if any(token in text for token in ("设备", "元件", "equipment", "component")):
                item["role"] = "equipment_list"
            elif any(token in text for token in ("价格", "报价", "price", "quote")):
                item["role"] = "price_or_quote_table"
            else:
                item["role"] = "supplementary_table"

    @staticmethod
    def _choose_strategy(has_excel: bool, has_constraints: bool, has_pdf: bool, has_cad: bool) -> str:
        if has_excel and has_pdf and has_cad:
            return "excel_first_hybrid_drawing"
        if has_excel and has_cad:
            return "excel_first_cad"
        if has_excel and has_pdf:
            return "excel_first_pdf"
        if has_pdf and has_cad:
            return "drawing_first_hybrid"
        if has_cad:
            return "cad_first"
        if has_pdf:
            return "pdf_first"
        if has_excel or has_constraints:
            return "structured_materials_only"
        return "manual_required"

    @staticmethod
    def _warnings(files: list[dict[str, Any]], has_excel: bool, has_pdf: bool, has_cad: bool) -> list[str]:
        warnings = []
        if not has_excel:
            warnings.append("未发现设备清单 Excel，将以图纸识别结果作为候选 BOM 基础。")
        if not has_pdf:
            warnings.append("未发现 PDF，无法使用 PDF 视觉校验。")
        if not has_cad:
            warnings.append("未发现 DWG/DXF，无法使用 CAD 原生结构校验。")
        if any(item.get("quality") == "large_candidate" for item in files):
            warnings.append("发现大文件，后续应优先采用分块或 CAD Region 处理。")
        return warnings

    @staticmethod
    def _pdf_metadata(path: Path) -> dict[str, Any]:
        try:
            import fitz
            document = fitz.open(path)
            pages = len(document)
            first = document[0] if pages else None
            result = {"pages": pages, "firstPageWidth": first.rect.width if first else None, "firstPageHeight": first.rect.height if first else None}
            document.close()
            return result
        except Exception as exc:
            return {"error": str(exc)}

    @staticmethod
    def _excel_metadata(path: Path) -> dict[str, Any]:
        try:
            import openpyxl
            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
            sheets = list(workbook.sheetnames)
            workbook.close()
            return {"sheets": sheets, "parser": "openpyxl"}
        except Exception as exc:
            return {"error": str(exc)}

    @staticmethod
    def _detect_text_encoding(path: Path) -> str:
        data = path.read_bytes()[:4096]
        if data.startswith(b"\xef\xbb\xbf"):
            return "utf-8-sig"
        for encoding in ("utf-8", "gb18030"):
            try:
                data.decode(encoding)
                return encoding
            except UnicodeDecodeError:
                continue
        return "unknown"

    def _project_dir(self, project: str) -> Path | None:
        candidate = (self.root / project).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError:
            return None
        return candidate if candidate.is_dir() else None

    @staticmethod
    def _safe_name(value: str) -> str:
        return re.sub(r"[<>:\"/\\|?*]", "_", value.strip()) or "project"
