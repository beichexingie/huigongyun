from __future__ import annotations

import json
import csv
from datetime import datetime
from pathlib import Path

from core.models import AnalysisReport, DrawingFact
from core.settings import Settings
from pipeline.bom_generator import validate_bom
from pipeline.cabinet_pipeline import process_cabinets
from pipeline.cabinet_segmentation import split_cabinet_regions
from services.llm_client import CompatibleChatClient
from services.excel_export import export_project_bom
from services.ocr_service import run_ocr
from services.pdf_renderer import PdfRenderer
from services.trace_store import TraceStore


class AnalysisService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.renderer = PdfRenderer(settings.data_dir / "drawing_pages", settings.render_dpi)

    def _clients(self) -> tuple[CompatibleChatClient | None, CompatibleChatClient | None]:
        multimodal = CompatibleChatClient(
            self.settings.multimodal_api_url,
            self.settings.multimodal_api_key,
            self.settings.multimodal_model,
            self.settings.request_timeout,
            self.settings.use_system_proxy,
            self.settings.multimodal_max_tokens,
        ) if self.settings.multimodal_api_key else None
        text = CompatibleChatClient(
            self.settings.text_api_url,
            self.settings.text_api_key,
            self.settings.text_model,
            self.settings.request_timeout,
            self.settings.use_system_proxy,
            self.settings.text_llm_max_tokens,
        ) if self.settings.text_api_key and self.settings.text_api_url and self.settings.text_model else None
        return multimodal, text

    def configuration_issues(self) -> list[str]:
        issues: list[str] = []
        if not self.settings.multimodal_api_key:
            issues.append("未配置 MULTIMODAL_API_KEY。")
        if self.settings.text_api_key and not self.settings.text_api_url.rstrip("/").endswith("/chat/completions"):
            issues.append("TEXT_LLM_API_URL 应指向兼容接口的 /chat/completions 路径。")
        return issues

    def analyze(self, project: str, pdf_path: Path) -> AnalysisReport:
        report = AnalysisReport(project=project, input_pdf=str(pdf_path), generated_at=datetime.now().isoformat(timespec="seconds"))
        trace = TraceStore(self.settings.report_dir, project)
        report.artifacts = trace.artifacts
        try:
            trace.copy_file(pdf_path, "input")
            trace.write_manifest({
                "project": project,
                "input_pdf": str(pdf_path),
                "started_at": report.generated_at,
                "models": {
                    "multimodal": self.settings.multimodal_model,
                    "text": self.settings.text_model or None,
                },
                "offline_mode": self.settings.offline_mode,
            })
            pages = self.renderer.render(pdf_path, project)
            report.rendered_pages = [str(path) for path in pages]
            copied_pages = [str(trace.copy_file(path, "rendered_pages")) for path in pages]
            trace.write_json("01_rendered_pages.json", {
                "source_paths": report.rendered_pages,
                "archived_paths": copied_pages,
                "page_count": len(pages),
            })

            ocr_result = run_ocr(self.settings.root, pages)
            trace.write_json("02_ocr_result.json", ocr_result)

            crops = split_cabinet_regions(pages, project, trace.run_dir / "cabinet_crops")
            trace.write_json("03_cabinet_crops.json", [
                {"cabinet_id": crop.cabinet_id, "page_number": crop.page_number, "box": crop.box,
                 "image_path": str(crop.image_path), "strategy": crop.strategy}
                for crop in crops
            ])
            multimodal, text = self._clients()
            cabinet_results, items, errors = process_cabinets(
                crops, multimodal, text, self.settings.offline_mode,
                trace.run_dir / "cabinets", self.settings.cabinet_parallel_workers,
            )
            report.facts = DrawingFact(project_name=project, pages=len(pages), status="cabinet_pipeline")
            report.facts.raw_response = "\n\n".join(result.raw_description for result in cabinet_results if result.raw_description)
            report.facts.errors = errors.copy()
            report.bom = items
            report.errors.extend(errors)
            report.issues = validate_bom(items)
            report.status = "completed" if items else "needs_model"
            excel_path = export_project_bom(project, cabinet_results, trace.run_dir / "项目BOM.xlsx")
            report.artifacts["files"]["项目BOM.xlsx"] = str(excel_path)
            report.model_info = {
                "offline_mode": self.settings.offline_mode,
                "multimodal_model": self.settings.multimodal_model,
                "text_model": self.settings.text_model or None,
                "use_system_proxy": self.settings.use_system_proxy,
                "multimodal_max_image_dimension": self.settings.multimodal_max_image_dimension,
                "multimodal_jpeg_quality": self.settings.multimodal_jpeg_quality,
                "multimodal_max_tokens": self.settings.multimodal_max_tokens,
                "text_llm_max_tokens": self.settings.text_llm_max_tokens,
                "cabinet_parallel_workers": self.settings.cabinet_parallel_workers,
            }
            report.errors.extend(self.configuration_issues())
            report.summary = self._summary(items)
        except Exception as exc:
            report.status = "failed"
            report.errors.append(str(exc))
            trace.write_json("99_runtime_error.json", {"error": str(exc)})
        self.save(report)
        trace.write_json("90_final_report.json", report.to_dict())
        return report

    def save(self, report: AnalysisReport) -> Path:
        target = self.settings.report_dir / f"{report.project}.json"
        try:
            self._save_csv(report)
        except PermissionError:
            fallback = self.settings.report_dir / f"{report.project}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            self._save_csv(report, fallback)
            report.errors.append(f"主 CSV 被占用，已改写备用文件: {fallback}")
        target.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def csv_path(self, project: str) -> Path:
        return self.settings.report_dir / f"{project}.csv"

    def _save_csv(self, report: AnalysisReport, target: Path | None = None) -> Path:
        target = target or self.csv_path(report.project)
        columns = [
            "柜号", "物料名称", "规格型号", "单位", "数量", "品牌", "来源类型",
            "证据", "置信度", "待人工确认",
        ]
        with target.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            for item in report.bom:
                writer.writerow([
                    item.cabinet_no, item.material_name, item.specification or "", item.unit,
                    item.quantity if item.quantity is not None else "", item.brand or "",
                    item.source_type, item.evidence, item.confidence, "是" if item.needs_confirmation else "否",
                ])
        return target

    def load(self, project: str) -> dict:
        target = self.settings.report_dir / f"{project}.json"
        if not target.exists():
            return {"error": "尚未生成分析报告"}
        return json.loads(target.read_text(encoding="utf-8"))

    @staticmethod
    def _summary(items):
        grouped = {}
        for item in items:
            key = (item.material_name, item.specification, item.unit, item.brand)
            current = grouped.setdefault(key, {"material_name": item.material_name, "specification": item.specification, "unit": item.unit, "brand": item.brand, "quantity": 0, "source_types": set()})
            if isinstance(item.quantity, (int, float)):
                current["quantity"] += item.quantity
            current["source_types"].add(item.source_type)
        return [{**value, "source_types": sorted(value["source_types"])} for value in grouped.values()]
