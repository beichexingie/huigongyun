from __future__ import annotations

import json
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from core.models import CabinetBom, BomItem, bom_item_to_bom_dict, bom_item_to_component_dict, cabinet_to_bom_dict
from core.settings import Settings
from pipeline.bom_generator import validate_bom
from pipeline.cabinet_pipeline import CabinetResult, process_cabinets
from pipeline.cabinet_segmentation import CabinetCrop
from services.cad_region_filter_service import CadRegionFilterService
from services.cad_summary_context_service import CadSummaryContextService
from services.llm_client import CompatibleChatClient
from services.run_checkpoint_service import RunCheckpoint


class CadRegionBomError(ValueError):
    pass


class CadRegionBomService:
    """Convert LLM-selected CAD Region images through the existing PDF BOM pipeline."""

    def __init__(
        self,
        root: Path,
        settings: Settings,
        client_factory: Callable[[], tuple[CompatibleChatClient | None, CompatibleChatClient | None]],
        region_filter: CadRegionFilterService,
    ) -> None:
        self.root = root.resolve()
        self.settings = settings
        self.client_factory = client_factory
        self.region_filter = region_filter
        self.summary_context = CadSummaryContextService(lambda: self.client_factory()[1])
        self.region_root = self.root / ".huigongyun_data" / "project_runs"

    def generate(
        self,
        project: str,
        run_id: str = "",
        progress: Callable[[str, str, int], None] | None = None,
    ) -> dict[str, Any]:
        project_dir = self._project_dir(project)
        if project_dir is None:
            raise CadRegionBomError("项目不存在")
        run_id = run_id.strip() or self._current_run_id(project)
        if not run_id:
            raise CadRegionBomError("当前项目尚未生成 CAD Region")

        output_dir = self._run_dir(project, run_id)
        output_dir.mkdir(parents=True, exist_ok=True)
        checkpoint = RunCheckpoint(output_dir.parent, project, run_id)
        final_path = output_dir / "cad_region_bom.json"
        if checkpoint.reusable("cad_final_bom", [final_path]):
            cached = self._read_json(final_path)
            if cached:
                self._update(progress, "cad_bom_reused", "已复用已完成的 CAD BOM", 100)
                return cached

        summary_path = output_dir / "run_summary.json"
        summary = self._read_json(summary_path)
        images = summary.get("images") if isinstance(summary, dict) else None
        if not isinstance(images, list):
            raise CadRegionBomError("run_summary.json 缺少 images 数组")

        context_path = output_dir / "cad_summary_quote_context.txt"
        context_meta_path = output_dir / "cad_summary_context_meta.json"

        def context_progress(stage: str, message: str, percent: int) -> None:
            self._update(progress, stage, message, 5 + int(percent * 0.2))

        if checkpoint.reusable("cad_global_context", [context_path, context_meta_path]):
            cad_context = context_path.read_text(encoding="utf-8")
            self._update(progress, "cad_context_reused", "已复用 CAD 全局报价约束", 25)
        else:
            checkpoint.begin("cad_global_context")
            try:
                cad_context = self.summary_context.extract(summary, context_path, context_progress)
                checkpoint.complete("cad_global_context", [context_path, context_meta_path])
            except Exception as exc:
                checkpoint.fail("cad_global_context", exc)
                raise

        selection_path = output_dir / "region_prefilter_llm.json"
        if checkpoint.reusable("cad_region_filter", [selection_path]):
            selection = self._read_json(selection_path)
            self._update(progress, "cad_filter_reused", "已复用 CAD Region 筛选结果", 35)
        else:
            checkpoint.begin("cad_region_filter")
            try:
                self._update(progress, "cad_filtering", "正在使用文本模型筛选有效 CAD Region", 28)
                selection = self.region_filter.filter({
                    "project": project,
                    "runId": run_id,
                    "strategy": "llm",
                })
                checkpoint.complete("cad_region_filter", [selection_path])
            except Exception as exc:
                checkpoint.fail("cad_region_filter", exc)
                raise
        selected_ids = {
            str(value).strip() for value in selection.get("selectedImageIds", []) if str(value).strip()
        }

        crops: list[CabinetCrop] = []
        selected_regions: list[dict[str, Any]] = []
        for index, image in enumerate(images, 1):
            if not isinstance(image, dict):
                continue
            image_id = str(image.get("imageId") or "").strip()
            if image_id not in selected_ids:
                continue
            image_path = self._resolve_region_image(summary_path.parent, image)
            if not image_path.is_file():
                continue
            try:
                with Image.open(image_path) as source:
                    width, height = source.size
            except OSError:
                continue
            crops.append(CabinetCrop(
                cabinet_id=image_id,
                page_number=index,
                box=(0, 0, width, height),
                image_path=image_path,
                strategy="cad_region_llm_prefilter",
            ))
            selected_regions.append({
                "imageId": image_id,
                "imagePath": str(image_path),
                "text": image.get("text") or [],
                "width": width,
                "height": height,
            })

        multimodal, text = self.client_factory()
        if text is None:
            raise CadRegionBomError("未配置文本模型，无法生成 CAD BOM")

        cabinet_results = []
        visual_path = output_dir / "cad_visual_bom_items.json"
        visual_items: list[BomItem] = []
        errors: list[str] = []
        visual_reused = False
        if checkpoint.reusable("cad_cabinet_bom", [visual_path]):
            try:
                stored_rows = json.loads(visual_path.read_text(encoding="utf-8"))
                visual_items = self._deserialize_items(stored_rows)
                cabinet_results = self._deserialize_cabinet_results(
                    output_dir / "cabinets" / "cabinet_results.json"
                )
                visual_reused = True
                errors.append("已复用已完成的 CAD 柜体识别与视觉 BOM。")
                self._update(progress, "cad_recognizing_reused", f"已复用 {len(visual_items)} 条 CAD 视觉 BOM", 68)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                checkpoint.fail("cad_cabinet_bom", exc)
        if not visual_reused:
            checkpoint.begin("cad_cabinet_bom")
            try:
                if crops:
                    if multimodal is None:
                        raise CadRegionBomError("未配置多模态模型，无法识别 CAD Region 图片")
                    self._update(progress, "cad_recognizing", f"正在识别 {len(crops)} 个有效 CAD Region", 40)
                    cabinet_results, visual_items, recognition_errors = process_cabinets(
                        crops,
                        multimodal,
                        text,
                        False,
                        output_dir / "cabinets",
                        self.settings.cabinet_parallel_workers,
                        "CAD 独立图纸 BOM 阶段：不注入其他项目附件。",
                        None,
                        cad_global_context=cad_context,
                    )
                    errors.extend(recognition_errors)
                else:
                    errors.append("未选中适合视觉识别的柜体 Region，继续使用 CAD 全局说明生成待核验来源 BOM。")
                visual_path.write_text(
                    json.dumps([bom_item_to_bom_dict(item) for item in visual_items], ensure_ascii=False, indent=2, default=str),
                    encoding="utf-8",
                )
                checkpoint.complete("cad_cabinet_bom", [visual_path])
            except Exception as exc:
                checkpoint.fail("cad_cabinet_bom", exc)
                raise
        items = visual_items
        conflicts: list[dict[str, Any]] = []
        decisions: list[dict[str, Any]] = []
        self._update(progress, "cad_bom_validating", "正在校验 CAD 柜体 BOM", 92)
        issues = validate_bom(items)
        generated_at = datetime.now().isoformat(timespec="seconds")
        cabinets = []
        cabinet_records = []
        enriched_items: list[BomItem] = []
        for index, cabinet_result in enumerate(cabinet_results, 1):
            if not cabinet_result.cabinet_no:
                continue
            cabinet = CabinetBom(
                cabinet_id=f"cad_{index:04d}",
                cabinet_no=cabinet_result.cabinet_no,
                cabinet_name=cabinet_result.cabinet_name,
                cabinet_type=cabinet_result.cabinet_type,
                cabinet_specification=cabinet_result.cabinet_specification,
                cabinet_quantity=cabinet_result.cabinet_quantity,
                unit="台",
                evidence=f"CAD Region：第 {cabinet_result.page_number} 个识别区域",
                needs_confirmation=cabinet_result.error is not None or cabinet_result.cabinet_quantity is None,
            )
            cabinets.append(cabinet)
            cabinet_records.append(
                cabinet_to_bom_dict(cabinet)
            )
            for item in cabinet_result.bom or []:
                enriched_items.append(replace(
                    item,
                    cabinet_id=cabinet.cabinet_id,
                    cabinet_no=cabinet.cabinet_no,
                    cabinet_name=cabinet.cabinet_name,
                    cabinet_type=cabinet.cabinet_type,
                    cabinet_specification=cabinet.cabinet_specification,
                ))
        if enriched_items:
            items = enriched_items
        result = {
            "project": project,
            "runId": run_id,
            "generatedAt": generated_at,
            "strategy": "summary_context_then_region_vision_with_global_context",
            "selectedRegionCount": len(crops),
            "selectedImageIds": [crop.cabinet_id for crop in crops],
            "visualBomCount": len(visual_items),
            "bomCount": len(items),
            "cabinets": cabinet_records,
            "items": [bom_item_to_bom_dict(item) for item in items],
            "conflicts": conflicts,
            "decisions": decisions,
            "issues": issues,
            "errors": errors,
            "selection": selection,
            "selectedRegions": selected_regions,
            "globalContextPath": str(context_path),
            "outputDirectory": str(output_dir),
        }
        (output_dir / "cad_bom_conflicts.json").write_text(
            json.dumps(conflicts, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        (output_dir / "cad_bom_decisions.json").write_text(
            json.dumps(decisions, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        self._write_result(output_dir, result, cabinet_results, items)
        checkpoint.complete("cad_final_bom", [final_path])
        self._update(progress, "cad_bom_completed", f"CAD BOM 已生成，共 {len(items)} 项", 100)
        return result

    def load_latest(self, project: str) -> dict[str, Any]:
        project_root = self.output_root / self._safe_name(project) / "cad_bom"
        if not project_root.is_dir():
            return {}
        candidates = sorted(
            project_root.glob("*/cad_region_bom.json"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        return self._read_json(candidates[0]) if candidates else {}

    @staticmethod
    def _update(progress, stage: str, message: str, percent: int) -> None:
        if progress:
            progress(stage, message, percent)

    def _current_run_id(self, project: str) -> str:
        project_root = self.region_root / self._safe_name(project)
        current = self._read_json(project_root / "current_run.json")
        if not current:
            current = self._read_json(project_root / "cad_runs" / "current_run.json")
        return str(current.get("runId") or "").strip() if isinstance(current, dict) else ""

    def _run_dir(self, project: str, run_id: str) -> Path:
        project_root = self.region_root / self._safe_name(project)
        candidates = (
            project_root / self._safe_name(run_id) / "cad-run",
            project_root / "cad_runs" / self._safe_name(run_id),
            project_root / "audit_runs" / self._safe_name(run_id) / "cad-run",
        )
        return next((path for path in candidates if path.is_dir()), candidates[0])

    @staticmethod
    def _resolve_region_image(run_dir: Path, image: dict[str, Any]) -> Path:
        relative = str(image.get("imageFile") or "").replace("\\", "/").strip()
        if relative:
            candidate = (run_dir / Path(relative)).resolve()
            try:
                candidate.relative_to(run_dir.resolve())
                return candidate
            except ValueError:
                pass
        image_id = str(image.get("imageId") or "").strip()
        return run_dir / "regions" / image_id / "region.png"

    def _project_dir(self, project: str) -> Path | None:
        candidate = (self.root / project).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError:
            return None
        return candidate if candidate.is_dir() else None

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        if not path.is_file():
            return {}
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _deserialize_items(rows: Any) -> list[BomItem]:
        if not isinstance(rows, list):
            return []
        items: list[BomItem] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            material_name = str(row.get("material_name") or row.get("materialName") or "").strip()
            if not material_name:
                continue
            quantity = row.get("quantity")
            try:
                quantity = float(quantity) if quantity not in (None, "") else None
            except (TypeError, ValueError):
                quantity = None
            items.append(BomItem(
                item_id=str(row.get("item_id") or row.get("itemId") or ""),
                cabinet_no=str(row.get("cabinet_no") or "待确认柜号"),
                material_name=material_name,
                cabinet_id=row.get("cabinet_id"),
                cabinet_name=row.get("cabinet_name"),
                cabinet_type=row.get("cabinet_type"),
                cabinet_specification=row.get("cabinet_specification"),
                specification=row.get("specification"),
                unit=str(row.get("unit") or "项"),
                quantity=quantity,
                quantity_scope=str(row.get("quantity_scope") or "per_cabinet"),
                brand=row.get("brand"),
                evidence=str(row.get("evidence") or ""),
            ))
        return items

    @classmethod
    def _deserialize_cabinet_results(cls, path: Path) -> list[CabinetResult]:
        if not path.is_file():
            return []
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return []
        if not isinstance(rows, list):
            return []
        results: list[CabinetResult] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            cabinet_no = str(row.get("cabinet_no") or "").strip()
            if not cabinet_no:
                continue
            bom = cls._deserialize_items(row.get("bom"))
            for item in bom:
                item.cabinet_no = cabinet_no
                item.cabinet_name = row.get("cabinet_name")
                item.cabinet_type = row.get("cabinet_type")
                item.cabinet_specification = row.get("cabinet_specification")
            results.append(CabinetResult(
                cabinet_no=cabinet_no,
                cabinet_name=row.get("cabinet_name"),
                page_number=int(row.get("page_number") or 0),
                crop_path=str(row.get("crop_path") or ""),
                crop_box=tuple(row.get("crop_box") or (0, 0, 0, 0)),
                strategy=str(row.get("strategy") or "cad_region_llm_prefilter"),
                raw_description=str(row.get("raw_description") or ""),
                bom=bom,
                error=row.get("error"),
                cabinet_quantity=row.get("cabinet_quantity"),
                cabinet_type=row.get("cabinet_type"),
                cabinet_specification=row.get("cabinet_specification"),
            ))
        return results

    @staticmethod
    def _write_result(output_dir: Path, result: dict[str, Any], cabinet_results, items: list[BomItem]) -> None:
        (output_dir / "cad_region_bom.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        for legacy_name in ("cad_cabinet_results.json", "cad_bom_items.json"):
            legacy_path = output_dir / legacy_name
            if legacy_path.is_file():
                legacy_path.unlink()

    @staticmethod
    def _safe_name(value: str) -> str:
        return "".join(character if character not in '<>:"/\\|?*' else "_" for character in value).strip(" .")
