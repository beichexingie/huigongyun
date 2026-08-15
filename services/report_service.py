from __future__ import annotations

import json
import csv
from datetime import datetime
from dataclasses import asdict
from pathlib import Path

from PIL import Image

from core.models import AnalysisReport, CabinetBom, BomItem, DrawingFact, bom_item_to_bom_dict, cabinet_identity_key
from core.knowledge_base import KnowledgeBase
from core.settings import Settings
from pipeline.bom_generator import validate_bom
from pipeline.cabinet_pipeline import CabinetResult, process_cabinets
from pipeline.cabinet_segmentation import split_cabinet_regions
from services.llm_client import CompatibleChatClient
from services.excel_export import export_project_bom
from services.cabinet_view_service import build_cabinet_views, cabinet_quote_summaries
from services.ocr_service import run_ocr
from services.pdf_renderer import PdfRenderer
from services.trace_store import TraceStore
from services.serper_client import SerperClient


class AnalysisService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.renderer = PdfRenderer(settings.data_dir / "drawing_pages", settings.render_dpi)
        self.serper = SerperClient(
            settings.serper_api_key,
            settings.serper_api_url,
            settings.data_dir / "web_search_cache",
            timeout=min(settings.request_timeout, 60),
            num_results=settings.serper_num_results,
            cache_days=settings.web_research_cache_days,
        )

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
            self.settings.text_llm_reasoning_effort,
            self.settings.text_llm_thinking,
            self.settings.text_llm_json_mode,
        ) if self.settings.text_api_key and self.settings.text_api_url and self.settings.text_model else None
        return multimodal, text

    @staticmethod
    def _read_trace_json(trace: TraceStore, name: str) -> dict | list | None:
        path = trace.run_dir / name
        if not path.is_file() or path.stat().st_size <= 0:
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        return value if isinstance(value, (dict, list)) else None

    @staticmethod
    def _cached_rendered_pages(trace: TraceStore) -> list[Path] | None:
        payload = AnalysisService._read_trace_json(trace, "01_rendered_pages.json")
        if not isinstance(payload, dict):
            return None
        source_paths = payload.get("source_paths")
        archived_paths = payload.get("archived_paths")
        candidates = source_paths if isinstance(source_paths, list) else []
        fallback = archived_paths if isinstance(archived_paths, list) else []
        pages: list[Path] = []
        for index, value in enumerate(candidates):
            path = Path(str(value))
            if not path.is_file() and index < len(fallback):
                path = Path(str(fallback[index]))
            if path.is_file():
                pages.append(path)
        return pages or None

    @staticmethod
    def _cached_crops(trace: TraceStore) -> list:
        from pipeline.cabinet_segmentation import CabinetCrop

        payload = AnalysisService._read_trace_json(trace, "03_cabinet_crops.json")
        if not isinstance(payload, list):
            return []
        crops: list[CabinetCrop] = []
        for row in payload:
            if not isinstance(row, dict):
                return []
            image_path = Path(str(row.get("image_path") or ""))
            box = row.get("box")
            if not image_path.is_file() or not isinstance(box, (list, tuple)) or len(box) != 4:
                return []
            try:
                crop = CabinetCrop(
                    cabinet_id=str(row.get("cabinet_id") or ""),
                    page_number=int(row.get("page_number") or 0),
                    box=tuple(int(value) for value in box),
                    image_path=image_path,
                    strategy=str(row.get("strategy") or "cached"),
                )
            except (TypeError, ValueError):
                return []
            if not crop.cabinet_id or crop.page_number <= 0:
                return []
            crops.append(crop)
        return crops

    def configuration_issues(self) -> list[str]:
        issues: list[str] = []
        if not self.settings.multimodal_api_key:
            issues.append("未配置 MULTIMODAL_API_KEY。")
        if self.settings.text_api_key and not self.settings.text_api_url.rstrip("/").endswith("/chat/completions"):
            issues.append("TEXT_LLM_API_URL 应指向兼容接口的 /chat/completions 路径。")
        return issues

    def analyze(
        self,
        project: str,
        pdf_path: Path,
        progress=None,
        run_dir: Path | None = None,
    ) -> AnalysisReport:
        def update(stage: str, message: str, percent: int) -> None:
            if progress:
                progress(stage, message, percent)

        report = AnalysisReport(project=project, input_pdf=str(pdf_path), generated_at=datetime.now().isoformat(timespec="seconds"))
        trace = TraceStore(self.settings.report_dir, project, run_dir=run_dir)
        report.artifacts = trace.artifacts
        try:
            update("preparing", "正在准备项目资料", 5)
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
            cached_pages = self._cached_rendered_pages(trace)
            if cached_pages:
                pages = cached_pages
                update("rendering_reused", "已复用已完成的 PDF 页面渲染", 15)
            else:
                update("rendering", "正在渲染 PDF 图纸", 15)
                pages = self.renderer.render(pdf_path, project)
            report.rendered_pages = [str(path) for path in pages]
            rendered_snapshot = self._read_trace_json(trace, "01_rendered_pages.json")
            if not isinstance(rendered_snapshot, dict):
                copied_pages = [str(trace.copy_file(path, "rendered_pages")) for path in pages]
                trace.write_json("01_rendered_pages.json", {
                    "source_paths": report.rendered_pages,
                    "archived_paths": copied_pages,
                    "page_count": len(pages),
                })

            cached_quality = self._read_trace_json(trace, "01_pdf_page_quality.json")
            if isinstance(cached_quality, dict) and isinstance(cached_quality.get("pages"), list):
                page_quality = cached_quality["pages"]
            else:
                page_quality = self._assess_rendered_pages(pages)
                trace.write_json("01_pdf_page_quality.json", {
                    "totalPageCount": len(pages),
                    "usablePageCount": sum(1 for quality in page_quality if quality["usable"]),
                    "pages": page_quality,
                })
            usable_pages = [
                page for page, quality in zip(pages, page_quality, strict=True)
                if quality["usable"]
            ]

            cabinet_results: list[CabinetResult] = []
            items: list[BomItem] = []
            errors: list[str] = []
            ocr_result: dict = {"status": "skipped", "reason": "未执行 OCR", "rows": []}
            crops = []
            if not usable_pages:
                errors.append(
                    "PDF 渲染页有效图素不足，判定为低质量或空白图纸；已跳过 OCR、柜体切分和视觉模型调用，本次 PDF 不参与 BOM 融合。"
                )
                ocr_result = {
                    "status": "skipped",
                    "reason": "所有 PDF 渲染页均未通过有效图素质量检查",
                    "rows": [],
                }
                trace.write_json("02_ocr_result.json", ocr_result)
                trace.write_json("03_cabinet_crops.json", [])
                update("pdf_quality_skipped", "PDF 图纸质量不足，已跳过视觉识别", 82)
            else:
                skipped_count = len(pages) - len(usable_pages)
                if skipped_count:
                    errors.append(f"已跳过 {skipped_count} 页低质量或空白 PDF 渲染页，仅对 {len(usable_pages)} 页有效图纸执行识别。")

                cached_ocr = self._read_trace_json(trace, "02_ocr_result.json")
                if isinstance(cached_ocr, dict) and cached_ocr.get("status") not in {"failed", "error"}:
                    ocr_result = cached_ocr
                    update("ocr_reused", "已复用已完成的 PDF OCR 结果", 30)
                else:
                    update("ocr", "正在提取图纸文字和参数", 30)
                    ocr_result = run_ocr(self.settings.root, usable_pages)
                    trace.write_json("02_ocr_result.json", ocr_result)

                crops = self._cached_crops(trace)
                if crops:
                    update("segmenting_reused", "已复用已完成的 PDF 柜体切分结果", 42)
                else:
                    update("segmenting", "正在切分柜体区域", 42)
                    crops = split_cabinet_regions(usable_pages, project, trace.run_dir / "cabinet_crops")
                    trace.write_json("03_cabinet_crops.json", [
                        {"cabinet_id": crop.cabinet_id, "page_number": crop.page_number, "box": crop.box,
                         "image_path": str(crop.image_path), "strategy": crop.strategy}
                        for crop in crops
                    ])
                multimodal, text = self._clients()
                update("recognizing", f"正在识别 {len(crops)} 个柜体区域", 55)
                cabinet_results, items, recognition_errors = process_cabinets(
                    crops, multimodal, text, self.settings.offline_mode,
                    trace.run_dir / "cabinets", self.settings.cabinet_parallel_workers,
                    "PDF 独立图纸 BOM 阶段：不注入其他项目附件。", None,
                )
                errors.extend(recognition_errors)
            report.facts = DrawingFact(
                project_name=project,
                pages=len(pages),
                status="pdf_bom_source_ready" if usable_pages else "pdf_source_skipped_low_quality",
            )
            report.facts.raw_response = "\n\n".join(result.raw_description for result in cabinet_results if result.raw_description)
            report.facts.errors = errors.copy()
            update("saving_pdf_bom", "正在保存独立 PDF 图纸 BOM", 88)
            report.quote = {}
            report.bom = items
            report.cabinets = [
                CabinetBom(
                    cabinet_id=f"pdf_{index:04d}",
                    cabinet_no=result.cabinet_no,
                    cabinet_name=result.cabinet_name,
                    cabinet_type=result.cabinet_type,
                    cabinet_specification=result.cabinet_specification,
                    cabinet_quantity=result.cabinet_quantity,
                    unit="台",
                    evidence=f"PDF 第 {result.page_number} 页柜体识别",
                    needs_confirmation=result.error is not None or result.cabinet_quantity is None,
                )
                for index, result in enumerate(cabinet_results, 1)
                if result.cabinet_no
            ]
            trace.write_json("04_pdf_bom_items.json", [bom_item_to_bom_dict(item) for item in items])
            report.errors.extend(errors)
            report.issues = validate_bom(items)
            report.status = "completed" if items else "needs_model"
            if usable_pages:
                excel_path = export_project_bom(project, cabinet_results, trace.run_dir / "PDF图纸BOM.xlsx")
                report.artifacts["files"]["PDF图纸BOM.xlsx"] = str(excel_path)
            report.model_info = {
                "pipeline": "pdf_bom_source",
                "source_eligible": bool(usable_pages),
                "pdf_quality": {
                    "total_page_count": len(pages),
                    "usable_page_count": len(usable_pages),
                    "quality_file": "01_pdf_page_quality.json",
                },
                "offline_mode": self.settings.offline_mode,
                "multimodal_model": self.settings.multimodal_model,
                "text_model": self.settings.text_model or None,
                "use_system_proxy": self.settings.use_system_proxy,
                "multimodal_max_image_dimension": self.settings.multimodal_max_image_dimension,
                "multimodal_jpeg_quality": self.settings.multimodal_jpeg_quality,
                "multimodal_max_tokens": self.settings.multimodal_max_tokens,
                "text_llm_max_tokens": self.settings.text_llm_max_tokens,
                "text_llm_reasoning_effort": self.settings.text_llm_reasoning_effort or None,
                "text_llm_thinking": self.settings.text_llm_thinking,
                "text_llm_json_mode": self.settings.text_llm_json_mode,
                "cabinet_parallel_workers": self.settings.cabinet_parallel_workers,
                "post_processing_deferred": ["knowledge_base", "web_research", "quote"],
            }
            message = "PDF 独立图纸 BOM 已生成，等待多来源融合" if usable_pages else "PDF 图纸质量不足，已跳过该来源并等待多来源融合"
            update("completed", message, 100)
            report.errors.extend(self.configuration_issues())
            report.summary = self._summary(items)
        except Exception as exc:
            report.status = "failed"
            report.errors.append(str(exc))
            trace.write_json("99_runtime_error.json", {"error": str(exc)})
        self.save(report)
        include_pricing = report.model_info.get("pipeline") != "pdf_bom_source"
        trace.write_json("90_final_report.json", report.to_dict(include_pricing=include_pricing))
        return report

    def save(self, report: AnalysisReport) -> Path:
        target = self.settings.report_dir / f"{report.project}.json"
        try:
            self._save_csv(report)
        except PermissionError:
            fallback = self.settings.report_dir / f"{report.project}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            self._save_csv(report, fallback)
            report.errors.append(f"主 CSV 被占用，已改写备用文件: {fallback}")
        include_pricing = report.model_info.get("pipeline") != "pdf_bom_source"
        target.write_text(
            json.dumps(report.to_dict(include_pricing=include_pricing), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target

    def csv_path(self, project: str) -> Path:
        return self.settings.report_dir / f"{project}.csv"

    def _save_csv(self, report: AnalysisReport, target: Path | None = None) -> Path:
        target = target or self.csv_path(report.project)
        columns = [
            "柜号", "柜体名称", "柜型", "柜体规格", "物料名称", "规格型号", "单位", "数量", "品牌",
            "证据", "单价", "金额", "价格类型", "价格来源", "报价日期",
        ]
        with target.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            for item in report.bom:
                writer.writerow([
                    item.cabinet_no, item.material_name, item.specification or "", item.unit,
                    item.quantity if item.quantity is not None else "", item.brand or "",
                    item.source_type, item.selection_source, item.product_id or "", item.evidence,
                    item.confidence, item.unit_price if item.unit_price is not None else "",
                    item.amount if item.amount is not None else "", item.price_type or "",
                    item.price_source or "", item.price_confidence if item.price_confidence is not None else "",
                    item.price_observed_at or "", "是" if item.needs_confirmation else "否",
                ])
        return target

    def load(self, project: str) -> dict:
        target = self.settings.report_dir / f"{project}.json"
        if not target.exists():
            return {"error": "尚未生成分析报告"}
        report = json.loads(target.read_text(encoding="utf-8"))
        return self._normalize_saved_report(report, target)

    def _normalize_saved_report(self, report: dict, target: Path | None = None) -> dict:
        """Repair legacy placeholder brands/models when a report is loaded.

        Older runs were generated before the strict brand/model normalization
        pass.  Keep the report usable without spending another multimodal
        request: normalize BOM rows, quote lines, CSV and Excel in place.
        """
        if not isinstance(report, dict) or not isinstance(report.get("bom"), list):
            return report
        items: list[BomItem] = []
        for raw in report.get("bom", []):
            if not isinstance(raw, dict) or not raw.get("material_name"):
                continue
            items.append(BomItem(
                item_id=str(raw.get("item_id") or ""),
                cabinet_no=str(raw.get("cabinet_no") or "待识别"),
                material_name=str(raw.get("material_name") or ""),
                specification=raw.get("specification"),
                unit=str(raw.get("unit") or "项"),
                quantity=raw.get("quantity"),
                brand=raw.get("brand"),
                source_type=str(raw.get("source_type") or "rule_inferred"),
                evidence=str(raw.get("evidence") or ""),
                confidence=float(raw.get("confidence", 0) or 0),
                needs_confirmation=bool(raw.get("needs_confirmation", True)),
                selection_source=str(raw.get("selection_source") or "model"),
                product_id=raw.get("product_id"),
                unit_price=raw.get("unit_price"),
                amount=raw.get("amount"),
                price_type=raw.get("price_type"),
                price_source=raw.get("price_source"),
                price_confidence=raw.get("price_confidence"),
                price_observed_at=raw.get("price_observed_at"),
                procurement_scope=str(raw.get("procurement_scope") or "new_purchase"),
            ))
        if not items:
            return report
        knowledge_base = KnowledgeBase(self.settings.root)
        items, stats = knowledge_base.apply_quoteable_defaults(items)
        items, normalized_stats = knowledge_base.normalize_brand_model_fields(items)
        stats.update(normalized_stats)
        changed = False
        by_id = {item.item_id: item for item in items}
        for raw in report.get("bom", []):
            item = by_id.get(str(raw.get("item_id") or "")) if isinstance(raw, dict) else None
            if not item:
                continue
            for key in ("brand", "specification", "evidence", "needs_confirmation", "selection_source"):
                value = getattr(item, key)
                if raw.get(key) != value:
                    raw[key] = value
                    changed = True
        lines = report.get("quote", {}).get("lines", []) if isinstance(report.get("quote"), dict) else []
        for line in lines:
            item = by_id.get(str(line.get("item_id") or "")) if isinstance(line, dict) else None
            if not item:
                continue
            for key in ("brand", "specification"):
                value = getattr(item, key)
                if line.get(key) != value:
                    line[key] = value
                    changed = True
        # ``summary`` is denormalized in saved reports.  Rebuild it after
        # cleaning the BOM so legacy placeholders cannot remain visible in
        # the summary sheet/API response.
        rebuilt_summary = self._summary(items)
        if report.get("summary") != rebuilt_summary:
            report["summary"] = rebuilt_summary
            changed = True
        if not changed:
            return report
        model_info = report.setdefault("model_info", {})
        kb_stats = model_info.setdefault("knowledge_base", {})
        kb_stats.update(stats)
        target = target or (self.settings.report_dir / f"{report.get('project') or '报告'}.json")
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        self._save_csv_payload(report)
        try:
            self._export_requoted_excel(report)
        except Exception as exc:
            report.setdefault("errors", []).append(f"历史报告字段已修复，但 Excel 自动重建失败: {exc}")
        return report

    def requote(self, project: str, payload: dict) -> dict:
        """Apply batch human price/discount/extra-cost overrides to a report.

        This deliberately edits only the selected report and leaves the
        knowledge base unchanged.  A future run can therefore be compared
        with the human-confirmed quote rather than silently learning from it.
        """
        report = self.load(project)
        if report.get("error"):
            return report
        overrides = payload.get("price_overrides") or []
        by_id = {str(item.get("item_id")): item for item in report.get("bom", []) if item.get("item_id")}
        lines = quote_lines = (report.get("quote") or {}).get("lines") or []
        line_by_id = {
            str(line.get("item_id")): line
            for line in lines
            if isinstance(line, dict) and line.get("item_id")
        }
        cabinet_quantities = {
            str(cabinet.get("cabinet_id")): cabinet.get("cabinet_quantity")
            for cabinet in report.get("cabinets", [])
            if isinstance(cabinet, dict) and cabinet.get("cabinet_id")
        }
        changed = 0
        for override in overrides:
            if not isinstance(override, dict):
                continue
            item = by_id.get(str(override.get("item_id") or ""))
            price = override.get("unit_price")
            if not item or not isinstance(price, (int, float)) or float(price) < 0 or float(price) > 10_000_000:
                continue
            item["unit_price"] = float(price)
            quantity = item.get("quantity")
            line = line_by_id.get(str(item.get("item_id") or ""), {})
            cabinet_quantity = line.get("cabinet_quantity")
            if not isinstance(cabinet_quantity, (int, float)):
                cabinet_quantity = cabinet_quantities.get(str(item.get("cabinet_id") or ""))
            if item.get("quantity_scope") == "project_total":
                effective_quantity = quantity
            elif isinstance(quantity, (int, float)):
                effective_quantity = float(quantity) * (
                    float(cabinet_quantity) if isinstance(cabinet_quantity, (int, float)) else 1.0
                )
            else:
                effective_quantity = None
            item["amount"] = float(price) * effective_quantity if isinstance(effective_quantity, (int, float)) else None
            item["price_type"] = "manual_override"
            item["price_source"] = "human_confirmation"
            item["price_confidence"] = 1.0
            item["price_observed_at"] = datetime.now().date().isoformat()
            changed += 1
        quote = report.setdefault("quote", {})
        for item_id, item in by_id.items():
            line = line_by_id.get(item_id)
            if line:
                for key in ("unit_price", "amount", "price_type", "price_source", "price_confidence", "price_observed_at"):
                    line[key] = item.get(key)
        factor = payload.get("discount_factor", quote.get("discount_factor", 1.0))
        try:
            factor = float(factor)
        except (TypeError, ValueError):
            factor = 1.0
        factor = min(max(factor, 0.0), 2.0)
        extras_input = payload.get("extra_costs") or quote.get("extra_costs") or {}
        extras: dict[str, float] = {}
        for name in ("labor", "freight", "packaging", "commissioning"):
            value = extras_input.get(name, 0) if isinstance(extras_input, dict) else 0
            try:
                extras[name] = max(float(value or 0), 0.0)
            except (TypeError, ValueError):
                extras[name] = 0.0
        known_subtotal = sum(float(item.get("amount") or 0) for item in report.get("bom", []))
        pending = sum(1 for item in report.get("bom", []) if item.get("amount") is None)
        extra_total = sum(extras.values())
        quote.update({
            "discount_factor": factor,
            "price_mode": "discounted_price" if factor != 1.0 else "list_price",
            "extra_costs": extras,
            "subtotal_known_or_estimated": round(known_subtotal, 2),
            "discounted_subtotal": round(known_subtotal * factor, 2),
            "extra_cost_total": round(extra_total, 2),
            "total": None if pending else round(known_subtotal * factor + extra_total, 2),
            "pending_line_count": pending,
            "manual_override_count": changed,
            "last_updated_at": datetime.now().isoformat(timespec="seconds"),
            "notice": "已应用人工确认的单价/折扣/附加费用；未确认数量或价格的行仍不进入正式合价。",
        })
        target = self.settings.report_dir / f"{project}.json"
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        self._save_csv_payload(report)
        try:
            excel_target = self._export_requoted_excel(report)
            if excel_target:
                report.setdefault("artifacts", {}).setdefault("files", {})["项目BOM.xlsx"] = str(excel_target)
                target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            report.setdefault("errors", []).append(f"人工报价已保存，但 Excel 更新失败: {exc}")
        return report

    def _save_csv_payload(self, report: dict, target: Path | None = None) -> Path:
        target = target or self.csv_path(str(report.get("project") or "报价"))
        columns = [
            "柜号", "物料名称", "规格型号", "单位", "数量", "品牌", "来源类型",
            "选型来源", "产品目录ID", "证据", "置信度", "单价", "金额", "价格类型",
            "价格来源", "价格置信度", "报价日期", "待人工确认",
        ]
        with target.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            for item in report.get("bom", []):
                writer.writerow([
                    item.get("cabinet_no", ""), item.get("cabinet_name") or "", item.get("cabinet_type") or "",
                    item.get("cabinet_specification") or "", item.get("material_name", ""), item.get("specification") or "",
                    item.get("unit", ""), item.get("quantity") if item.get("quantity") is not None else "",
                    item.get("brand") or "", item.get("evidence", ""),
                    item.get("unit_price") if item.get("unit_price") is not None else "",
                    item.get("amount") if item.get("amount") is not None else "", item.get("price_type") or "",
                    item.get("price_source") or "", item.get("price_observed_at") or "",
                ])
        return target

    def _export_requoted_excel(self, report: dict) -> Path | None:
        """Rebuild the workbook from the saved report after a manual re-quote."""
        cabinet_rows = [row for row in report.get("cabinets", []) if isinstance(row, dict)]
        cabinets_by_id = {
            str(row.get("cabinet_id")): row
            for row in cabinet_rows
            if row.get("cabinet_id")
        }
        cabinets_by_key = {
            cabinet_identity_key(row.get("cabinet_no"), row.get("cabinet_name"), row.get("cabinet_id")): row
            for row in cabinet_rows
        }
        grouped: dict[str, dict] = {}
        for raw in report.get("bom", []):
            if not isinstance(raw, dict) or not raw.get("material_name"):
                continue
            cabinet_id = str(raw.get("cabinet_id") or "")
            cabinet_meta = cabinets_by_id.get(cabinet_id) or cabinets_by_key.get(
                cabinet_identity_key(raw.get("cabinet_no"), raw.get("cabinet_name"), cabinet_id)
            ) or {}
            cabinet_no = str(cabinet_meta.get("cabinet_no") or raw.get("cabinet_no") or "待确认柜号")
            cabinet_name = cabinet_meta.get("cabinet_name") or raw.get("cabinet_name")
            if cabinet_identity_key(cabinet_no, cabinet_name, None)[0] == "pending":
                continue
            group_key = str(cabinet_meta.get("cabinet_id") or cabinet_id) or "|".join(
                cabinet_identity_key(cabinet_no, cabinet_name, raw.get("item_id"))
            )
            item = BomItem(
                item_id=str(raw.get("item_id") or ""),
                cabinet_no=cabinet_no,
                material_name=str(raw["material_name"]),
                cabinet_id=cabinet_id or str(cabinet_meta.get("cabinet_id") or group_key),
                cabinet_name=cabinet_name,
                cabinet_type=cabinet_meta.get("cabinet_type") or raw.get("cabinet_type"),
                cabinet_specification=cabinet_meta.get("cabinet_specification") or raw.get("cabinet_specification"),
                specification=raw.get("specification"),
                unit=str(raw.get("unit") or "项"),
                quantity=raw.get("quantity"),
                quantity_scope=str(raw.get("quantity_scope") or "per_cabinet"),
                brand=raw.get("brand"),
                source_type=str(raw.get("source_type") or "rule_inferred"),
                evidence=str(raw.get("evidence") or ""),
                confidence=float(raw.get("confidence", 0) or 0),
                needs_confirmation=bool(raw.get("needs_confirmation", True)),
                selection_source=str(raw.get("selection_source") or "model"),
                product_id=raw.get("product_id"),
                unit_price=raw.get("unit_price"),
                amount=raw.get("amount"),
                price_type=raw.get("price_type"),
                price_source=raw.get("price_source"),
                price_confidence=raw.get("price_confidence"),
                price_observed_at=raw.get("price_observed_at"),
                procurement_scope=str(raw.get("procurement_scope") or "new_purchase"),
            )
            group = grouped.setdefault(group_key, {"cabinet": cabinet_meta, "items": []})
            group["items"].append(item)
        if not grouped:
            return None
        results = []
        cabinets = []
        for group_key, group in grouped.items():
            rows = group["items"]
            meta = group["cabinet"] if isinstance(group["cabinet"], dict) else {}
            first = rows[0]
            cabinet_id = str(meta.get("cabinet_id") or first.cabinet_id or group_key)
            cabinet_no = str(meta.get("cabinet_no") or first.cabinet_no or "待确认柜号")
            cabinet_name = meta.get("cabinet_name") or first.cabinet_name
            cabinet_type = meta.get("cabinet_type") or first.cabinet_type
            cabinet_specification = meta.get("cabinet_specification") or first.cabinet_specification
            cabinet_quantity = meta.get("cabinet_quantity")
            results.append(CabinetResult(
                cabinet_no=cabinet_no,
                cabinet_name=cabinet_name,
                page_number=0,
                crop_path="",
                crop_box=(0, 0, 0, 0),
                strategy="requote",
                bom=rows,
                cabinet_quantity=cabinet_quantity,
                cabinet_type=cabinet_type,
                cabinet_specification=cabinet_specification,
                cabinet_id=cabinet_id,
            ))
            cabinets.append(CabinetBom(
                cabinet_id=cabinet_id,
                cabinet_no=cabinet_no,
                cabinet_name=cabinet_name,
                cabinet_type=cabinet_type,
                cabinet_specification=cabinet_specification,
                cabinet_quantity=cabinet_quantity,
                needs_confirmation=bool(meta.get("needs_confirmation", True)),
            ))
        views = build_cabinet_views(results)
        report.setdefault("quote", {})["cabinet_summaries"] = cabinet_quote_summaries(views)

        run_dir = Path(str(report.get("artifacts", {}).get("run_dir") or ""))
        allowed_roots = (
            self.settings.report_dir.resolve(),
            (self.settings.data_dir / "project_runs").resolve(),
        )
        try:
            resolved_run_dir = run_dir.resolve()
        except OSError:
            run_dir = self.settings.report_dir
        else:
            if not any(self._is_relative_to(resolved_run_dir, root) for root in allowed_roots):
                run_dir = self.settings.report_dir
        audit_dir = run_dir / "audit-run"
        audit_dir.mkdir(parents=True, exist_ok=True)
        (audit_dir / "cabinet_views.json").write_text(
            json.dumps(views, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        target = run_dir / "项目BOM.xlsx"
        return export_project_bom(
            str(report.get("project") or "项目"),
            views,
            target,
            quote=report.get("quote"),
            project_input_context=str(report.get("artifacts", {}).get("project_input_context") or ""),
        )

    @staticmethod
    def _is_relative_to(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False

    @staticmethod
    def _assess_rendered_pages(pages: list[Path]) -> list[dict[str, object]]:
        """Reject near-blank renders before expensive OCR and multimodal calls."""
        results: list[dict[str, object]] = []
        for page in pages:
            try:
                with Image.open(page) as source:
                    gray = source.convert("L")
                    gray.thumbnail((1200, 1200))
                    pixels = list(gray.getdata())
                total = len(pixels)
                if not total:
                    raise ValueError("渲染图像为空")
                non_white_ratio = sum(pixel < 235 for pixel in pixels) / total
                dark_ratio = sum(pixel < 200 for pixel in pixels) / total
                usable = non_white_ratio >= 0.015 and dark_ratio >= 0.008
                results.append({
                    "page": page.name,
                    "usable": usable,
                    "nonWhiteRatio": round(non_white_ratio, 6),
                    "darkPixelRatio": round(dark_ratio, 6),
                    "reason": "有效图素满足识别条件" if usable else "有效图素过少，接近空白或不可识别图像",
                })
            except (OSError, ValueError) as exc:
                results.append({
                    "page": page.name,
                    "usable": False,
                    "nonWhiteRatio": 0.0,
                    "darkPixelRatio": 0.0,
                    "reason": f"无法读取渲染图像：{exc}",
                })
        return results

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
