from __future__ import annotations

import json
import csv
from datetime import datetime
from dataclasses import asdict
from pathlib import Path

from core.models import AnalysisReport, BomItem, DrawingFact
from core.settings import Settings
from core.knowledge_base import KnowledgeBase
from core.project_context import build_project_input_context
from core.web_research_candidates import WebResearchCandidateStore
from pipeline.bom_generator import validate_bom
from pipeline.cabinet_pipeline import CabinetResult, process_cabinets
from pipeline.cabinet_segmentation import split_cabinet_regions
from services.llm_client import CompatibleChatClient
from services.excel_export import export_project_bom
from services.ocr_service import run_ocr
from services.pdf_renderer import PdfRenderer
from services.quote_service import build_quote
from services.trace_store import TraceStore
from services.serper_client import SerperClient
from services.web_research import WebResearchService
from services.model_selection import select_missing_models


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
            project_input = build_project_input_context(pdf_path.parent.parent)
            trace.write_text("00_project_input_context.txt", project_input)
            report.artifacts["project_input_context"] = project_input
            knowledge_base = KnowledgeBase(self.settings.root)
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
                project_input, knowledge_base,
            )
            report.facts = DrawingFact(project_name=project, pages=len(pages), status="cabinet_pipeline")
            report.facts.raw_response = "\n\n".join(result.raw_description for result in cabinet_results if result.raw_description)
            report.facts.errors = errors.copy()
            items, knowledge_stats = knowledge_base.apply(items)
            # Optional network research runs after the authoritative project/
            # drawing facts and local rules have produced a first BOM. It only
            # fills missing candidates and prices, and keeps every source
            # auditable for later human confirmation.
            research = WebResearchService(
                self.serper,
                text,
                self.settings.web_research_max_items,
                offline=self.settings.offline_mode,
            )
            items, research_trace, research_errors = research.run(items, project_input)
            report.errors.extend(research_errors)
            trace.write_json("06_web_research.json", research_trace)
            # The network step is evidence gathering.  A separate text-model
            # selection step must turn a missing brand/model into one
            # quoteable default instead of leaving a multi-brand "candidate".
            items, selection_errors, selection_trace = select_missing_models(
                items,
                text,
                knowledge_base,
                project_input,
                offline=self.settings.offline_mode,
            )
            report.errors.extend(selection_errors)
            trace.write_json("06b_model_selection.json", selection_trace)
            # Final low-confidence brand family fallback runs only after web
            # research, preserving the required priority: input/drawing >
            # network/model evidence > local category default.
            items, brand_stats = knowledge_base.apply_category_brand_defaults(items)
            knowledge_stats.update(brand_stats)
            # Turn the selected family into one concrete, quoteable default
            # where the model/network still did not provide a usable model.
            # This never overwrites input/drawing/model values.
            items, component_defaults = knowledge_base.apply_deterministic_component_defaults(items)
            knowledge_stats.update(component_defaults)
            items, quoteable_defaults = knowledge_base.apply_quoteable_defaults(items)
            knowledge_stats.update(quoteable_defaults)
            items, normalized_fields = knowledge_base.normalize_brand_model_fields(items)
            knowledge_stats.update(normalized_fields)
            candidate_archive = {"enabled": False, "note": "已由 WEB_RESEARCH_ARCHIVE_CANDIDATES 禁用。"}
            if self.settings.web_research_archive_candidates:
                try:
                    candidate_archive = WebResearchCandidateStore(
                        self.settings.root,
                        self.settings.web_research_candidate_max_records,
                    ).archive(project, trace.run_dir.name, research_trace)
                except (OSError, ValueError, TypeError) as exc:
                    # Candidate persistence is auxiliary; a locked or
                    # read-only archive must not discard an otherwise valid BOM.
                    candidate_archive = {"enabled": False, "error": str(exc)}
                    report.errors.append(f"网络候选保存失败（不影响 BOM）: {exc}")
            trace.write_json("07_web_research_candidate_archive.json", candidate_archive)
            # Accessory rules may append items, so push the final list back into
            # the cabinet results before Excel/JSON artifacts are written.
            by_cabinet: dict[str, list] = {}
            for item in items:
                by_cabinet.setdefault(item.cabinet_no, []).append(item)
            for cabinet in cabinet_results:
                cabinet.bom = by_cabinet.get(cabinet.cabinet_no, [])
                cabinet_dir = trace.run_dir / "cabinets" / cabinet.cabinet_no
                if cabinet_dir.is_dir():
                    (cabinet_dir / "05_bom.json").write_text(json.dumps({
                        "cabinet_no": cabinet.cabinet_no,
                        "cabinet_name": cabinet.cabinet_name,
                        "items": [asdict(item) for item in cabinet.bom],
                    }, ensure_ascii=False, indent=2), encoding="utf-8")
            (trace.run_dir / "cabinets" / "cabinet_results.json").write_text(
                json.dumps([asdict(result) for result in cabinet_results], ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )
            quote, quote_errors, quote_trace = build_quote(
                items, knowledge_base, text, self.settings.offline_mode, project_input,
            )
            report.quote = quote
            report.errors.extend(quote_errors)
            if quote_trace:
                trace.write_json("08_quote_model_trace.json", quote_trace)
            knowledge_stats["runtime_prices_applied"] = int(quote.get("direct_price_line_count", 0) or 0)
            trace.write_json("07_knowledge_base_stats.json", knowledge_stats)
            report.bom = items
            report.errors.extend(errors)
            report.issues = validate_bom(items)
            report.status = "completed" if items else "needs_model"
            excel_path = export_project_bom(
                project,
                cabinet_results,
                trace.run_dir / "项目BOM.xlsx",
                quote=quote,
                project_input_context=project_input,
            )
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
                "text_llm_reasoning_effort": self.settings.text_llm_reasoning_effort or None,
                "text_llm_thinking": self.settings.text_llm_thinking,
                "text_llm_json_mode": self.settings.text_llm_json_mode,
                "cabinet_parallel_workers": self.settings.cabinet_parallel_workers,
                "knowledge_base": knowledge_stats,
                "web_research": {
                    "enabled": self.serper.enabled,
                    "max_items": self.settings.web_research_max_items,
                    "cache_days": self.settings.web_research_cache_days,
                    "archive_candidates": self.settings.web_research_archive_candidates,
                    "candidate_archive": candidate_archive,
                },
                "project_input_context_chars": len(project_input),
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
            "选型来源", "产品目录ID", "证据", "置信度", "单价", "金额", "价格类型",
            "价格来源", "价格置信度", "报价日期", "待人工确认",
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
            item["amount"] = float(price) * quantity if isinstance(quantity, (int, float)) else None
            item["price_type"] = "manual_override"
            item["price_source"] = "human_confirmation"
            item["price_confidence"] = 1.0
            item["price_observed_at"] = datetime.now().date().isoformat()
            changed += 1
        quote = report.setdefault("quote", {})
        lines = quote.get("lines") or []
        line_by_id = {str(line.get("item_id")): line for line in lines if line.get("item_id")}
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
                    item.get("cabinet_no", ""), item.get("material_name", ""), item.get("specification") or "",
                    item.get("unit", ""), item.get("quantity") if item.get("quantity") is not None else "",
                    item.get("brand") or "", item.get("source_type", ""), item.get("selection_source", ""),
                    item.get("product_id") or "", item.get("evidence", ""), item.get("confidence", ""),
                    item.get("unit_price") if item.get("unit_price") is not None else "",
                    item.get("amount") if item.get("amount") is not None else "", item.get("price_type") or "",
                    item.get("price_source") or "", item.get("price_confidence") if item.get("price_confidence") is not None else "",
                    item.get("price_observed_at") or "", "是" if item.get("needs_confirmation") else "否",
                ])
        return target

    def _export_requoted_excel(self, report: dict) -> Path | None:
        """Rebuild the workbook from the saved report after a manual re-quote."""
        rows_by_cabinet: dict[str, list[BomItem]] = {}
        for raw in report.get("bom", []):
            if not isinstance(raw, dict) or not raw.get("material_name"):
                continue
            item = BomItem(
                item_id=str(raw.get("item_id") or ""),
                cabinet_no=str(raw.get("cabinet_no") or "待识别"),
                material_name=str(raw["material_name"]),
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
            )
            rows_by_cabinet.setdefault(item.cabinet_no, []).append(item)
        if not rows_by_cabinet:
            return None
        results = [CabinetResult(no, no, 0, "", (0, 0, 0, 0), "requote", bom=rows) for no, rows in sorted(rows_by_cabinet.items())]
        from services.excel_export import export_project_bom

        run_dir = Path(str(report.get("artifacts", {}).get("run_dir") or ""))
        root = self.settings.report_dir.resolve()
        try:
            run_dir.resolve().relative_to(root)
        except (ValueError, OSError):
            run_dir = self.settings.report_dir
        target = run_dir / "项目BOM.xlsx"
        return export_project_bom(
            str(report.get("project") or "项目"),
            results,
            target,
            quote=report.get("quote"),
            project_input_context=str(report.get("artifacts", {}).get("project_input_context") or ""),
        )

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
