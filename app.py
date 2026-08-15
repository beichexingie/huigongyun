from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import uuid
from dataclasses import asdict
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from core.settings import Settings
from core.knowledge_base import KnowledgeBase
from core.models import AnalysisReport, DrawingFact, bom_item_to_bom_dict, bom_item_to_quote_dict, bom_result_to_dict, cabinet_display_name, cabinet_identity_key, cabinet_to_bom_dict
from core.project_context import build_project_input_context
from pipeline.bom_generator import validate_bom
from pipeline.cabinet_pipeline import CabinetResult
from services.excel_export import export_project_bom
from services.cabinet_view_service import build_cabinet_views, cabinet_quote_summaries
from services.cad_region_bom_service import CadRegionBomError, CadRegionBomService
from services.cad_region_service import CadRegionError, CadRegionService
from services.cad_file_quality_service import CadFileQualityService
from services.cad_region_filter_service import CadRegionFilterError, CadRegionFilterService
from services.constrained_bom_fusion_service import BomFusionError, ConstrainedBomFusionService
from services.dwg_converter_service import DwgConversionError, DwgConverterService
from services.project_inventory_service import ProjectInventoryService
from services.project_source_analysis_service import ProjectSourceAnalysisError, ProjectSourceAnalysisService
from services.quote_service import build_quote
from services.report_service import AnalysisService
from services.run_checkpoint_service import RunCheckpoint
from services.web_research import WebResearchService


ROOT = Path(__file__).resolve().parent
SETTINGS = Settings.load(ROOT)
SERVICE = AnalysisService(SETTINGS)
CAD_REGION_SERVICE = CadRegionService(ROOT)
CAD_FILE_QUALITY_SERVICE = CadFileQualityService(ROOT)
PROJECT_INVENTORY_SERVICE = ProjectInventoryService(ROOT)
PROJECT_SOURCE_ANALYSIS_SERVICE = ProjectSourceAnalysisService(ROOT)
DWG_CONVERTER_SERVICE = DwgConverterService(
    ROOT,
    executable=SETTINGS.oda_file_converter or None,
    timeout_seconds=SETTINGS.oda_file_converter_timeout,
)
CAD_REGION_FILTER_SERVICE = CadRegionFilterService(
    ROOT,
    text_client_factory=lambda: SERVICE._clients()[1],
)


def write_audit_json(audit_dir: Path, name: str, value: object) -> Path:
    path = audit_dir / name
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return path


def _cabinet_display_items(items: list[dict]) -> list[dict]:
    """Return cabinet-local BOM rows with amounts based on per-cabinet quantity."""
    result = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        row = dict(raw)
        unit_price = row.get("unit_price")
        quantity = row.get("quantity")
        if isinstance(unit_price, (int, float)) and isinstance(quantity, (int, float)):
            row["project_amount"] = row.get("amount")
            row["cabinet_amount"] = round(float(unit_price) * float(quantity), 2)
        else:
            row["cabinet_amount"] = None
        result.append(row)
    return result


def write_audit_text(audit_dir: Path, name: str, value: str) -> Path:
    path = audit_dir / name
    path.write_text(value, encoding="utf-8")
    return path


def read_json_file(path: Path, default: object) -> object:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return default
    return value


def retain_identified_cabinet_bom(cabinets: list, items: list) -> tuple[list, list, list]:
    """Keep only BOM rows that belong to a real, user-identifiable cabinet."""
    identified_cabinets = []
    cabinet_ids_by_identity: dict[tuple[str, str, str], str] = {}
    for cabinet in cabinets:
        identity = cabinet_identity_key(
            getattr(cabinet, "cabinet_no", None),
            getattr(cabinet, "cabinet_name", None),
            None,
        )
        if identity[0] == "pending":
            continue
        cabinet_id = str(getattr(cabinet, "cabinet_id", "") or "")
        if not cabinet_id:
            continue
        identified_cabinets.append(cabinet)
        cabinet_ids_by_identity.setdefault(identity, cabinet_id)

    identified_ids = {str(cabinet.cabinet_id) for cabinet in identified_cabinets}
    retained_items = []
    excluded_items = []
    for item in items:
        cabinet_id = str(getattr(item, "cabinet_id", "") or "")
        if cabinet_id in identified_ids:
            retained_items.append(item)
            continue
        identity = cabinet_identity_key(
            getattr(item, "cabinet_no", None),
            getattr(item, "cabinet_name", None),
            None,
        )
        matched_cabinet_id = cabinet_ids_by_identity.get(identity)
        if matched_cabinet_id:
            item.cabinet_id = matched_cabinet_id
            retained_items.append(item)
            continue
        excluded_items.append(item)
    return identified_cabinets, retained_items, excluded_items


CAD_REGION_BOM_SERVICE = CadRegionBomService(
    ROOT,
    SETTINGS,
    client_factory=SERVICE._clients,
    region_filter=CAD_REGION_FILTER_SERVICE,
)
BOM_FUSION_SERVICE = ConstrainedBomFusionService(
    ROOT,
    text_client_factory=lambda: SERVICE._clients()[1],
)
MAX_CAD_REQUEST_BYTES = 180 * 1024 * 1024
TASKS: dict[str, dict] = {}
TASKS_LOCK = threading.Lock()
PROJECT_RUN_STAGES = (
    "inventory",
    "source_parsing",
    "pdf_source",
    "cad_source",
    "llm_fusion",
    "knowledge_base",
    "web_research",
    "quote",
    "final_report",
)


def create_task(project: str, file_name: str, file_type: str) -> str:
    task_id = f"task_{uuid.uuid4().hex}"
    with TASKS_LOCK:
        TASKS[task_id] = {
            "taskId": task_id,
            "project": project,
            "fileName": file_name,
            "fileType": file_type,
            "status": "processing",
            "stage": "queued",
            "message": "任务已进入处理队列",
            "progress": 0,
        }
    return task_id


def update_task(task_id: str, **values) -> None:
    with TASKS_LOCK:
        if task_id in TASKS:
            TASKS[task_id].update(values)


def get_task(task_id: str) -> dict | None:
    with TASKS_LOCK:
        task = TASKS.get(task_id)
        return dict(task) if task else None


def find_input_file(project: str, file_name: str, suffixes: set[str] | None = None) -> Path | None:
    if project not in project_names():
        return None
    project_dir = ROOT / project
    input_dir = project_dir / "输入资料"
    search_root = input_dir if input_dir.is_dir() else project_dir
    for path in search_root.glob("*"):
        if path.is_file() and path.name == file_name and (not suffixes or path.suffix.lower() in suffixes):
            return path
    return None


def task_for_file(project: str, file_name: str) -> dict | None:
    with TASKS_LOCK:
        matches = [
            task for task in TASKS.values()
            if task.get("project") == project and task.get("fileName") == file_name
        ]
        return dict(matches[-1]) if matches else None


def project_run_root(project: str) -> Path:
    return ROOT / ".huigongyun_data" / "project_runs" / PROJECT_SOURCE_ANALYSIS_SERVICE._safe_name(project)


def project_run_dir(project: str, run_id: str) -> Path:
    return project_run_root(project) / PROJECT_SOURCE_ANALYSIS_SERVICE._safe_name(run_id)


def ensure_project_run(project: str, run_id: str = "") -> str:
    current = CAD_FILE_QUALITY_SERVICE.get_current_run(project)
    requested_run_id = run_id.strip()
    reusable_current = current if isinstance(current, dict) and current.get("status") in {"processing", "pending", "region_pending"} else None
    current_run_id = str((current or {}).get("runId") or "").strip() if isinstance(current, dict) else ""
    effective_run_id = requested_run_id or str((reusable_current or {}).get("runId") or "").strip()
    if not effective_run_id:
        effective_run_id = datetime.now().strftime("run_%Y%m%dT%H%M%S_%f")
    run_dir = project_run_dir(project, effective_run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    current_path = project_run_root(project) / "current_run.json"
    current_state = current if requested_run_id and requested_run_id == current_run_id else reusable_current or {}
    current_state.update(
        {
            "project": project,
            "runId": effective_run_id,
            "startedAt": current_state.get("startedAt") or datetime.now().isoformat(timespec="seconds"),
            "status": current_state.get("status") or "processing",
        }
    )
    current_path.parent.mkdir(parents=True, exist_ok=True)
    current_path.write_text(json.dumps(current_state, ensure_ascii=False, indent=2), encoding="utf-8")
    return effective_run_id


def run_pdf_task(task_id: str, project: str, pdf_path: Path, run_id: str) -> None:
    try:
        def progress(stage: str, message: str, percent: int) -> None:
            update_task(task_id, stage=stage, message=message, progress=percent)

        run_id = ensure_project_run(project, run_id)
        run_dir = project_run_dir(project, run_id)
        update_task(task_id, runId=run_id, stage="preparing", message="正在创建本次统一运行目录", progress=2)
        report = SERVICE.analyze(project, pdf_path, progress=progress, run_dir=run_dir / "pdf")
        report.artifacts["run_id"] = run_id
        report.artifacts["project_run_dir"] = str(run_dir)
        (run_dir / "pdf_report.json").write_text(
            json.dumps(report.to_dict(include_pricing=False), ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        source_eligible = bool((report.model_info or {}).get("source_eligible", True))
        message = "PDF 独立图纸 BOM 已生成，等待多来源融合" if source_eligible else "PDF 图纸质量不足，已跳过该来源并等待多来源融合"
        update_task(
            task_id,
            status="completed",
            stage="completed",
            message=message,
            progress=100,
            result=report.to_dict(include_pricing=False),
        )
    except Exception as exc:
        update_task(task_id, status="failed", stage="failed", message=f"PDF 处理失败：{exc}", progress=100, error=str(exc))


def run_dwg_task(task_id: str, project: str, drawing_name: str, file_data: str) -> None:
    try:
        update_task(task_id, stage="saving", message="正在保存 DWG 原文件", progress=15)
        update_task(task_id, stage="converting", message="正在调用 ODA 转换 DXF", progress=35)
        result = DWG_CONVERTER_SERVICE.convert_payload({
            "project": project,
            "drawingName": drawing_name,
            "fileDataBase64": file_data,
        })
        quality = result.get("quality", {}) if isinstance(result, dict) else {}
        update_task(
            task_id,
            status="completed" if quality.get("cadStatus") in {"parser_ready", "region_pending", "content_ready"} else "failed",
            stage=quality.get("stage", "conversion_completed"),
            message=quality.get("message", "DXF 已生成，但尚未通过结构校验"),
            progress=100,
            result=result,
            quality=quality,
            error=None if quality.get("usable") else quality.get("message"),
        )
    except Exception as exc:
        update_task(task_id, status="failed", stage="failed", message=f"DWG 处理失败：{exc}", progress=100, error=str(exc))


def start_pdf_task(project: str, pdf_path: Path, run_id: str = "") -> tuple[str, str]:
    effective_run_id = ensure_project_run(project, run_id)
    task_id = create_task(project, pdf_path.name, "PDF")
    update_task(task_id, runId=effective_run_id)
    threading.Thread(
        target=run_pdf_task,
        args=(task_id, project, pdf_path, effective_run_id),
        daemon=True,
    ).start()
    return task_id, effective_run_id


def start_dwg_task(project: str, drawing_path: Path) -> str:
    import base64

    task_id = create_task(project, drawing_path.name, "DWG")

    def worker() -> None:
        try:
            encoded = base64.b64encode(drawing_path.read_bytes()).decode("ascii")
            run_dwg_task(task_id, project, drawing_path.name, encoded)
        except Exception as exc:
            update_task(task_id, status="failed", stage="failed", message=f"DWG 读取失败：{exc}", progress=100, error=str(exc))

    threading.Thread(target=worker, daemon=True).start()
    return task_id


def run_project_bom_task(task_id: str, project: str, run_id: str = "") -> None:
    audit_dir: Path | None = None
    checkpoint: RunCheckpoint | None = None
    current_stage = "initializing"
    try:
        audit_run_id = ensure_project_run(project, run_id)
        output_dir = project_run_dir(project, audit_run_id)
        audit_dir = output_dir / "audit-run"
        output_dir.mkdir(parents=True, exist_ok=True)
        audit_dir.mkdir(parents=True, exist_ok=True)
        checkpoint = RunCheckpoint(output_dir, project, audit_run_id)
        update_task(
            task_id,
            runId=audit_run_id,
            stage="initializing",
            message="正在载入本次运行的检查点",
            progress=1,
        )
        manifest = {
            "project": project,
            "taskId": task_id,
            "auditRunId": audit_run_id,
            "startedAt": datetime.now().isoformat(timespec="seconds"),
            "cadRunId": run_id or None,
            "auditDirectory": str(audit_dir),
            "projectRunDirectory": str(output_dir),
            "stages": list(PROJECT_RUN_STAGES),
        }
        manifest_path = output_dir / "00_run_manifest.json"
        if manifest_path.is_file():
            previous_manifest = read_json_file(manifest_path, {})
            if isinstance(previous_manifest, dict):
                previous_stages = previous_manifest.get("stages")
                if not isinstance(previous_stages, list):
                    previous_stages = []
                merged_stages = list(dict.fromkeys([
                    *PROJECT_RUN_STAGES,
                    *(str(stage) for stage in previous_stages if isinstance(stage, str)),
                ]))
                previous_manifest.update({
                    "project": project,
                    "taskId": task_id,
                    "auditRunId": audit_run_id,
                    "cadRunId": run_id or previous_manifest.get("cadRunId"),
                    "resumedAt": datetime.now().isoformat(timespec="seconds"),
                    "stages": merged_stages,
                })
                manifest = previous_manifest
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        (audit_dir / "00_audit_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        final_report_path = output_dir / "final_report.json"
        if checkpoint.reusable("final_report", [final_report_path]):
            final_report = read_json_file(final_report_path, {})
            update_task(task_id, status="completed", stage="completed", message="已复用本次运行的最终 BOM 与报价结果", progress=100, result={"report": final_report, "auditRunId": audit_run_id})
            return

        inventory_path = audit_dir / "project_inventory.json"
        current_stage = "inventory"
        if checkpoint.reusable("inventory", [inventory_path]):
            inventory = read_json_file(inventory_path, {})
        else:
            checkpoint.begin("inventory")
            try:
                inventory = PROJECT_INVENTORY_SERVICE.inspect(project, persist=False)
                inventory_path.write_text(json.dumps(inventory, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
                checkpoint.complete("inventory", [inventory_path])
            except Exception as exc:
                checkpoint.fail("inventory", exc)
                raise
        source_analysis_artifacts = [
            output_dir / name
            for name in (
                "source_files.json",
                "excel_source_rows.json",
                "excel_bom.json",
                "excel_auxiliary_rows.json",
                "excel_auxiliary_constraints.json",
                "text_constraints.json",
            )
        ]
        current_stage = "source_parsing"
        if checkpoint.reusable("source_parsing", source_analysis_artifacts):
            source_analysis = PROJECT_SOURCE_ANALYSIS_SERVICE.load_snapshot(output_dir)
            update_task(task_id, stage="source_parsing_reused", message="已复用 Excel 与文本资料解析结果", progress=12)
        else:
            checkpoint.begin("source_parsing")
            try:
                update_task(task_id, stage="source_parsing", message="正在解析 Excel 和文本技术约束", progress=5)
                source_analysis = PROJECT_SOURCE_ANALYSIS_SERVICE.analyze(
                    project,
                    persist=False,
                    audit_dir=output_dir,
                )
                checkpoint.complete("source_parsing", source_analysis_artifacts)
            except Exception as exc:
                checkpoint.fail("source_parsing", exc)
                raise
        if not isinstance(source_analysis, dict):
            raise ValueError("资料解析检查点内容无效")
        excel_payload = source_analysis.get("excelBom")
        if isinstance(excel_payload, dict):
            excel_items, excel_cabinets = BOM_FUSION_SERVICE.deserialize_bom_result(excel_payload)
        else:
            excel_items = BOM_FUSION_SERVICE.deserialize_items(excel_payload)
            excel_cabinets = BOM_FUSION_SERVICE.deserialize_cabinets(source_analysis.get("excelCabinets"))
        if not excel_cabinets:
            excel_source_rows = source_analysis.get("excelSourceRows")
            if isinstance(excel_source_rows, list):
                excel_cabinets = PROJECT_SOURCE_ANALYSIS_SERVICE.excel_cabinets(excel_source_rows)
        constraints = source_analysis.get("constraints") if isinstance(source_analysis.get("constraints"), list) else []
        auxiliary_constraints = source_analysis.get("excelAuxiliaryConstraints")
        auxiliary_constraint_count = len(auxiliary_constraints) if isinstance(auxiliary_constraints, list) else 0
        if isinstance(auxiliary_constraints, list):
            constraints = constraints + auxiliary_constraints

        pdf_snapshot_path = output_dir / "pdf_bom.json"
        pdf_report: dict = {}
        current_stage = "pdf_source"
        if checkpoint.reusable("pdf_source", [pdf_snapshot_path]):
            pdf_rows = read_json_file(pdf_snapshot_path, {})
            update_task(task_id, stage="pdf_source_reused", message="已复用 PDF 图纸 BOM 来源", progress=15)
        else:
            checkpoint.begin("pdf_source")
            try:
                update_task(task_id, stage="pdf_loading", message="正在读取已有 PDF 图纸 BOM", progress=15)
                pdf_report = SERVICE.load(project)
                pdf_rows = bom_result_to_dict(
                    BOM_FUSION_SERVICE.deserialize_cabinets(pdf_report.get("cabinets") if isinstance(pdf_report, dict) else []),
                    BOM_FUSION_SERVICE.deserialize_items(pdf_report.get("bom") if isinstance(pdf_report, dict) else []),
                )
                pdf_snapshot_path.write_text(
                    json.dumps(pdf_rows, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
                )
                checkpoint.complete("pdf_source", [pdf_snapshot_path])
            except Exception as exc:
                checkpoint.fail("pdf_source", exc)
                raise
        if isinstance(pdf_rows, dict):
            pdf_items, pdf_cabinets = BOM_FUSION_SERVICE.deserialize_bom_result(pdf_rows)
        else:
            pdf_items, inferred_pdf_cabinets = BOM_FUSION_SERVICE.split_cabinet_records(
                BOM_FUSION_SERVICE.deserialize_items(pdf_rows)
            )
            pdf_cabinets = BOM_FUSION_SERVICE.deserialize_cabinets(
                pdf_report.get("cabinets") if isinstance(pdf_report, dict) else []
            ) or inferred_pdf_cabinets

        cad_items = []
        cad_cabinets = []
        cad_result: dict = {}
        effective_run_id = audit_run_id
        cad_summary_path = output_dir / "cad-run" / "run_summary.json"
        if cad_summary_path.is_file():
            cad_result_path = audit_dir / "cad_bom_result.json"
            current_stage = "cad_source"
            if checkpoint.reusable("cad_source", [cad_result_path]):
                cad_result = read_json_file(cad_result_path, {})
                update_task(task_id, stage="cad_source_reused", message="已复用 CAD 来源 BOM", progress=58)
            else:
                checkpoint.begin("cad_source")
                try:
                    def cad_progress(stage: str, message: str, percent: int) -> None:
                        update_task(task_id, stage=stage, message=message, progress=15 + int(percent * 0.45))

                    cad_result = CAD_REGION_BOM_SERVICE.generate(project, effective_run_id, cad_progress)
                    cad_result_path.write_text(
                        json.dumps(cad_result, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
                    )
                    checkpoint.complete("cad_source", [cad_result_path])
                except Exception as exc:
                    checkpoint.fail("cad_source", exc)
                    raise
            if not isinstance(cad_result, dict):
                raise ValueError("CAD 来源检查点内容无效")
            cad_items, cad_cabinets = BOM_FUSION_SERVICE.deserialize_bom_result(cad_result)
            cad_has_cabinet_links = any(
                item.cabinet_id and item.cabinet_no and item.cabinet_no != "待确认柜号"
                for item in cad_items
            )
            if not cad_items or not cad_has_cabinet_links:
                legacy_cabinet_results = read_json_file(
                    output_dir / "cad-run" / "cad_cabinet_results.json",
                    [],
                )
                cad_items, cad_cabinets = BOM_FUSION_SERVICE.deserialize_source_cabinets(
                    legacy_cabinet_results
                )
            if not cad_items:
                legacy_cad_items, inferred_cad_cabinets = BOM_FUSION_SERVICE.split_cabinet_records(
                    BOM_FUSION_SERVICE.deserialize_items(cad_result.get("items"))
                )
                cad_items = legacy_cad_items
                cad_cabinets = BOM_FUSION_SERVICE.deserialize_cabinets(cad_result.get("cabinets")) or inferred_cad_cabinets
        else:
            checkpoint.complete("cad_source", [], reused=True)
            update_task(
                task_id,
                stage="cad_skipped",
                message="当前 CAD 未生成有效 Region，本次融合跳过 CAD 来源",
                progress=58,
            )

        def fusion_progress(stage: str, message: str, percent: int) -> None:
            update_task(task_id, stage=stage, message=message, progress=60 + int(percent * 0.4))

        fusion_path = audit_dir / "constrained_bom_before_postprocessing.json"
        current_stage = "llm_fusion"
        if checkpoint.reusable("llm_fusion", [fusion_path]):
            fusion = read_json_file(fusion_path, {})
            update_task(task_id, stage="llm_fusion_reused", message="已复用多来源 BOM 融合结果", progress=84)
        else:
            checkpoint.begin("llm_fusion")
            try:
                fusion = BOM_FUSION_SERVICE.fuse(
                    project,
                    excel_items,
                    pdf_items,
                    cad_items,
                    constraints,
                    fusion_progress,
                    audit_dir,
                    excel_cabinets,
                    pdf_cabinets,
                    cad_cabinets,
                )
                checkpoint.complete("llm_fusion", [fusion_path])
            except Exception as exc:
                checkpoint.fail("llm_fusion", exc)
                raise
        if not isinstance(fusion, dict):
            raise ValueError("BOM 融合检查点内容无效")
        fused_items, fused_cabinets = BOM_FUSION_SERVICE.deserialize_bom_result(fusion)
        fused_before_postprocessing_count = len(fused_items)
        project_dir = ROOT / project
        project_input = build_project_input_context(project_dir)
        knowledge_base = KnowledgeBase(ROOT)
        knowledge_result_path = audit_dir / "knowledge_base_result.json"
        knowledge_stats_path = audit_dir / "knowledge_base_stats.json"
        current_stage = "knowledge_base"
        if checkpoint.reusable("knowledge_base", [knowledge_result_path, knowledge_stats_path]):
            knowledge_payload = read_json_file(knowledge_result_path, {})
            if isinstance(knowledge_payload, list):
                fused_items = BOM_FUSION_SERVICE.deserialize_items(knowledge_payload)
                reused_cabinets = []
            else:
                fused_items, reused_cabinets = BOM_FUSION_SERVICE.deserialize_bom_result(knowledge_payload)
            if reused_cabinets:
                fused_cabinets = reused_cabinets
            knowledge_stats = read_json_file(knowledge_stats_path, {})
            update_task(task_id, stage="knowledge_reused", message="已复用知识库标准化结果", progress=92)
        else:
            checkpoint.begin("knowledge_base")
            try:
                update_task(task_id, stage="knowledge", message="正在使用本地知识库标准化并补全融合 BOM", progress=92)
                write_audit_text(audit_dir, "project_input_context.txt", project_input)
                write_audit_json(audit_dir, "knowledge_base_input.json", {
                    "items": [bom_item_to_bom_dict(item) for item in fused_items],
                    "projectInputContextFile": "project_input_context.txt",
                })
                fused_items, knowledge_stats = knowledge_base.apply(fused_items)
                write_audit_json(audit_dir, "knowledge_base_result.json", bom_result_to_dict(fused_cabinets, fused_items))
                write_audit_json(audit_dir, "knowledge_base_stats.json", knowledge_stats)
                checkpoint.complete("knowledge_base", [knowledge_result_path, knowledge_stats_path])
            except Exception as exc:
                checkpoint.fail("knowledge_base", exc)
                raise
        if not isinstance(knowledge_stats, dict):
            knowledge_stats = {}
        fused_cabinets, fused_items, excluded_items = retain_identified_cabinet_bom(
            fused_cabinets,
            fused_items,
        )
        if excluded_items:
            write_audit_json(
                audit_dir,
                "excluded_unassigned_bom_items.json",
                [bom_item_to_bom_dict(item) for item in excluded_items],
            )
            knowledge_stats["excluded_unassigned_item_count"] = len(excluded_items)
        _, text_client = SERVICE._clients()

        research_result_path = audit_dir / "web_research_result.json"
        research_trace_path = audit_dir / "web_research_trace.json"
        research_errors_path = audit_dir / "web_research_errors.json"
        current_stage = "web_research"
        if checkpoint.reusable("web_research", [research_result_path, research_trace_path, research_errors_path]):
            research_payload = read_json_file(research_result_path, {})
            if isinstance(research_payload, list):
                fused_items = BOM_FUSION_SERVICE.deserialize_items(research_payload)
                reused_cabinets = []
            else:
                fused_items, reused_cabinets = BOM_FUSION_SERVICE.deserialize_bom_result(research_payload)
            if reused_cabinets:
                fused_cabinets = reused_cabinets
            research_trace = read_json_file(research_trace_path, {})
            research_errors = read_json_file(research_errors_path, [])
            update_task(task_id, stage="research_reused", message="已复用网络检索结果", progress=95)
        else:
            checkpoint.begin("web_research")
            try:
                update_task(task_id, stage="research", message="正在处理可选网络检索与高价值待确认项", progress=95)
                write_audit_json(audit_dir, "web_research_input.json", {
                    "items": [bom_item_to_bom_dict(item) for item in fused_items],
                    "offline": SETTINGS.offline_mode,
                    "maxItems": SETTINGS.web_research_max_items,
                    "projectInputContextFile": "project_input_context.txt",
                })
                research = WebResearchService(
                    SERVICE.serper,
                    text_client,
                    SETTINGS.web_research_max_items,
                    offline=SETTINGS.offline_mode,
                )
                fused_items, research_trace, research_errors = research.run(fused_items, project_input)
                write_audit_json(audit_dir, "web_research_result.json", bom_result_to_dict(fused_cabinets, fused_items))
                write_audit_json(audit_dir, "web_research_trace.json", research_trace)
                write_audit_json(audit_dir, "web_research_errors.json", research_errors)
                checkpoint.complete("web_research", [research_result_path, research_trace_path, research_errors_path])
            except Exception as exc:
                checkpoint.fail("web_research", exc)
                raise
        if not isinstance(research_trace, dict):
            research_trace = {}
        if not isinstance(research_errors, list):
            research_errors = []

        quote_result_path = audit_dir / "quote_result.json"
        quote_trace_path = audit_dir / "quote_model_trace.json"
        quote_errors_path = audit_dir / "quote_errors.json"
        current_stage = "quote"
        if checkpoint.reusable("quote", [quote_result_path, quote_trace_path, quote_errors_path]):
            quote = read_json_file(quote_result_path, {})
            quote_trace = read_json_file(quote_trace_path, {})
            quote_errors = read_json_file(quote_errors_path, [])
            update_task(task_id, stage="quote_reused", message="已复用报价结果", progress=98)
        else:
            checkpoint.begin("quote")
            try:
                update_task(task_id, stage="quoting", message="正在生成最终报价和导出文件", progress=98)
                write_audit_json(audit_dir, "quote_input.json", [bom_item_to_bom_dict(item) for item in fused_items])
                quote, quote_errors, quote_trace = build_quote(
                    fused_items,
                    knowledge_base,
                    text_client,
                    SETTINGS.offline_mode,
                    project_input,
                    {
                        cabinet.cabinet_id: float(cabinet.cabinet_quantity)
                        for cabinet in fused_cabinets
                        if isinstance(cabinet.cabinet_quantity, (int, float))
                    },
                )
                write_audit_json(audit_dir, "quote_result.json", quote)
                write_audit_json(audit_dir, "quote_model_trace.json", quote_trace)
                write_audit_json(audit_dir, "quote_errors.json", quote_errors)
                checkpoint.complete("quote", [quote_result_path, quote_trace_path, quote_errors_path])
            except Exception as exc:
                checkpoint.fail("quote", exc)
                raise
        if not isinstance(quote, dict):
            quote = {}
        if not isinstance(quote_trace, dict):
            quote_trace = {}
        if not isinstance(quote_errors, list):
            quote_errors = []
        items_by_cabinet_id: dict[str, list] = {}
        for item in fused_items:
            items_by_cabinet_id.setdefault(item.cabinet_id or "", []).append(item)
        cabinet_results = [
            CabinetResult(
                cabinet_id=cabinet.cabinet_id,
                cabinet_no=cabinet.cabinet_no,
                cabinet_name=cabinet.cabinet_name,
                page_number=0,
                crop_path="",
                crop_box=(0, 0, 0, 0),
                strategy="llm_constrained_multi_source_fusion",
                bom=items_by_cabinet_id.get(cabinet.cabinet_id, []),
                cabinet_quantity=cabinet.cabinet_quantity,
                cabinet_type=cabinet.cabinet_type,
                cabinet_specification=cabinet.cabinet_specification,
            )
            for cabinet in fused_cabinets
        ]
        cabinet_views = build_cabinet_views(cabinet_results)
        quote["cabinet_summaries"] = cabinet_quote_summaries(cabinet_views)
        write_audit_json(audit_dir, "cabinet_results.json", [asdict(item) for item in cabinet_results])
        write_audit_json(audit_dir, "cabinet_views.json", cabinet_views)
        excel_path = export_project_bom(
            project,
            cabinet_views,
            audit_dir / "项目BOM.xlsx",
            quote=quote,
            project_input_context=project_input,
        )
        latest_excel_path = output_dir / "项目BOM.xlsx"
        if latest_excel_path.resolve() != excel_path.resolve():
            shutil.copy2(excel_path, latest_excel_path)
        fusion["items"] = [bom_item_to_quote_dict(item) for item in fused_items]
        fusion["cabinets"] = [cabinet_to_bom_dict(cabinet) for cabinet in fused_cabinets]
        fusion["bomCount"] = len(fused_items)
        fusion["issues"] = validate_bom(fused_items)
        fusion["postProcessing"] = {
            "knowledgeBase": knowledge_stats,
            "webResearch": research_trace,
            "quoteTrace": quote_trace,
            "errors": research_errors + quote_errors,
        }
        fusion["quote"] = quote
        fusion["excelPath"] = str(excel_path)
        fusion["auditRunId"] = audit_run_id
        fusion["auditDirectory"] = str(audit_dir)
        (output_dir / "constrained_bom.json").write_text(
            json.dumps(fusion, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )

        current_stage = "final_report"
        checkpoint.begin("final_report")
        previous_report = SERVICE.load(project)
        input_pdf = str(previous_report.get("input_pdf") or "") if isinstance(previous_report, dict) else ""
        report = AnalysisReport(
            project=project,
            input_pdf=input_pdf,
            facts=DrawingFact(
                project_name=project,
                status="multi_source_fusion",
                notes=[
                    f"Excel BOM：{len(excel_items)} 项",
                    f"PDF BOM：{len(pdf_items)} 项",
                    f"CAD BOM：{len(cad_items)} 项",
                    f"文本约束：{len(constraints)} 条",
                    f"辅助 Excel 约束：{auxiliary_constraint_count} 条",
                ],
            ),
            bom=fused_items,
            cabinets=fused_cabinets,
            summary=SERVICE._summary(fused_items),
            quote=quote,
            issues=validate_bom(fused_items),
            status="completed" if fused_items else "needs_model",
            generated_at=datetime.now().isoformat(timespec="seconds"),
            model_info={
                "pipeline": "multi_source_llm_fusion",
                "multimodal_model": SETTINGS.multimodal_model,
                "text_model": SETTINGS.text_model or None,
            },
            artifacts={
                "run_dir": str(output_dir),
                "project_input_context": project_input,
                "files": {
                    "项目BOM.xlsx": str(excel_path),
                    "constrained_bom.json": str(output_dir / "constrained_bom.json"),
                },
            },
            errors=research_errors + quote_errors,
        )
        report_path = SERVICE.save(report)
        final_bom = bom_result_to_dict(fused_cabinets, fused_items, priced=True)
        final_report = report.to_dict()
        write_audit_json(audit_dir, "final_bom.json", final_bom)
        write_audit_json(audit_dir, "final_cabinets.json", [cabinet_to_bom_dict(cabinet) for cabinet in fused_cabinets])
        write_audit_json(audit_dir, "final_quote.json", quote)
        write_audit_json(audit_dir, "final_report.json", final_report)
        (output_dir / "final_report.json").write_text(
            json.dumps(final_report, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        checkpoint.complete("final_report", [output_dir / "final_report.json"])
        completed_at = datetime.now().isoformat(timespec="seconds")
        write_audit_json(audit_dir, "run_completed.json", {
            "status": "completed",
            "completedAt": completed_at,
            "project": project,
            "taskId": task_id,
            "auditRunId": audit_run_id,
            "counts": {
                "excel": len(excel_items),
                "pdf": len(pdf_items),
                "cad": len(cad_items),
                "fusedBeforePostProcessing": fused_before_postprocessing_count,
                "finalBom": len(fused_items),
                "conflicts": len(fusion.get("conflicts") or []),
            },
            "artifacts": {
                "excel": str(excel_path),
                "report": str(report_path),
                "constrainedBom": str(output_dir / "constrained_bom.json"),
            },
        })
        result = {
            "project": project,
            "auditRunId": audit_run_id,
            "auditDirectory": str(audit_dir),
            "sourceAnalysis": {
                "excelBomCount": len(excel_items),
                "pdfBomCount": len(pdf_items),
                "cadBomCount": len(cad_items),
                "constraintCount": len(constraints),
                "excelAuxiliaryConstraintCount": auxiliary_constraint_count,
            },
            "cad": cad_result,
            "fusion": fusion,
            "report": final_report,
        }
        update_task(
            task_id,
            status="completed",
            stage="completed",
            message=f"多来源融合 BOM 已生成，共 {fusion.get('bomCount', 0)} 项",
            progress=100,
            result=result,
        )
    except Exception as exc:
        if checkpoint is not None:
            checkpoint.fail(current_stage, exc)
        if audit_dir is not None:
            try:
                write_audit_json(audit_dir, "run_failed.json", {
                    "status": "failed",
                    "failedAt": datetime.now().isoformat(timespec="seconds"),
                    "project": project,
                    "taskId": task_id,
                    "error": str(exc),
                })
            except Exception:
                pass
        update_task(task_id, status="failed", stage="failed", message=f"多来源 BOM 生成失败：{exc}", progress=100, error=str(exc))


def start_project_bom_task(project: str, run_id: str = "") -> str:
    task_id = create_task(project, "多来源 BOM", "PROJECT_BOM")
    threading.Thread(target=run_project_bom_task, args=(task_id, project, run_id), daemon=True).start()
    return task_id


class AppServer(ThreadingHTTPServer):
    """Small local server tuned for browsers and long-running analyses."""

    # Browser pre-connect sockets must not prevent the process from exiting,
    # and a handful of idle sockets must not fill the default accept queue.
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def handle_error(self, request: object, client_address: object) -> None:
        print(f"处理请求失败（{client_address}）", file=sys.stderr, flush=True)
        super().handle_error(request, client_address)


def project_names() -> list[str]:
    return sorted(
        path.name for path in ROOT.iterdir()
        if path.is_dir() and not path.name.startswith(".")
        and path.name not in {"__pycache__", "core", "legacy", "pipeline", "services", "tools", "frontend"}
    )


def find_pdf(project: str) -> Path | None:
    if project not in project_names():
        return None
    project_dir = ROOT / project
    if not project_dir.is_dir():
        return None
    candidates = sorted(project_dir.rglob("*.pdf"))
    input_candidates = [path for path in candidates if "输入资料" in path.parts]
    return (input_candidates or candidates or [None])[0]


def project_files(project: str) -> list[dict]:
    if project not in project_names():
        return []
    project_dir = ROOT / project
    input_dir = project_dir / "\u8f93\u5165\u8d44\u6599"
    search_root = input_dir if input_dir.is_dir() else project_dir
    supported = {".pdf", ".xlsx", ".xls", ".xlsm", ".doc", ".docx", ".txt", ".csv", ".dwg", ".dxf"}
    labels = {
        ".pdf": "PDF", ".xlsx": "Excel", ".xls": "Excel", ".xlsm": "Excel",
        ".doc": "DOC", ".docx": "DOCX", ".txt": "TXT", ".csv": "CSV",
        ".dwg": "DWG", ".dxf": "DXF",
    }
    pdf_task = next((task for task in TASKS.values() if task.get("project") == project and task.get("fileType") == "PDF"), None)
    current_cad_run = CAD_FILE_QUALITY_SERVICE.get_current_run(project)
    report = SERVICE.load(project)
    report_completed = isinstance(report, dict) and report.get("status") == "completed"
    source_analysis = latest_project_source_analysis(project)
    analyzed_sources = {
        str(item.get("file") or "").strip()
        for item in source_analysis.get("sourceFiles", [])
        if isinstance(item, dict) and str(item.get("file") or "").strip()
    }
    files = []
    for path in sorted(search_root.glob("*")):
        if path.is_dir():
            continue
        if not path.is_file() or path.suffix.lower() not in supported:
            continue
        suffix = path.suffix.lower()
        if suffix == ".dxf":
            continue
        is_cad = suffix in {".dwg", ".dxf"}
        task = task_for_file(project, path.name)
        if task:
            status = task.get("status", "pending")
            stage = task.get("stage", "pending")
            message = task.get("message", "")
            progress = task.get("progress", 0)
            task_id = task.get("taskId")
            if is_cad and status == "completed":
                task_quality = task.get("quality")
                if not isinstance(task_quality, dict) or not task_quality.get("usable"):
                    dxf_path = path if suffix == ".dxf" else path.with_suffix(".dxf")
                    task_quality = CAD_FILE_QUALITY_SERVICE.inspect_pair(
                        path if suffix == ".dwg" else None,
                        dxf_path,
                        project=project,
                        drawing_name=dxf_path.name,
                    )
                if task_quality.get("cadStatus") == "content_ready":
                    stage = "region_generated"
                    message = task_quality.get("message", "CAD Region 内容已生成，可进入后续处理")
                elif task_quality.get("cadStatus") in {"parser_ready", "region_pending"}:
                    status = "pending"
                    stage = task_quality.get("stage", "region_pending")
                    message = task_quality.get("message", "CAD 结构已准备，等待生成 Region 内容")
                else:
                    status = "failed"
                    stage = task_quality.get("stage", "validation_failed")
                    message = task_quality.get("message", "CAD 尚未通过结构校验")
                    progress = 100
        elif is_cad and current_cad_run:
            run_drawing = str(current_cad_run.get("drawingName") or "")
            same_drawing = not run_drawing or Path(run_drawing).stem.lower() == path.stem.lower()
            run_status = str(current_cad_run.get("status") or "region_pending") if same_drawing else "region_pending"
            if run_status == "content_ready":
                status, stage, message, progress, task_id = "completed", "region_generated", "Region 内容已生成，可进入后续处理", 100, None
            elif run_status in {"region_pending", "content_not_generated"}:
                status, stage, message, progress, task_id = "pending", "region_pending", "CAD 结构已准备，等待生成有效 Region 内容", 100, None
            elif run_status == "failed":
                status, stage, message, progress, task_id = "failed", "validation_failed", "CAD 当前运行处理失败", 100, None
            else:
                status, stage, message, progress, task_id = "pending", "conversion_pending", "等待 CAD 处理", 0, None
        elif is_cad:
            dxf_path = path if suffix == ".dxf" else path.with_suffix(".dxf")
            if suffix == ".dwg" and dxf_path.is_file() and dxf_path.stat().st_size > 0:
                status, stage, message, progress, task_id = "completed", "dxf_ready", "已发现同名 DXF，可直接打开 CAD Viewer", 100, None
            elif suffix == ".dwg" and not dxf_path.is_file():
                status, stage, message, progress, task_id = "pending", "conversion_pending", "尚未完成 CAD 转换和解析，暂不能判断文件是否可用", 0, None
            else:
                status, stage, message, progress, task_id = "pending", "run_required", "请开始一次 CAD 处理运行后生成 Region", 0, None
        elif path.name in analyzed_sources:
            status, stage, message, progress, task_id = "completed", "source_analyzed", "已完成资料解析并纳入本次融合", 100, None
        elif suffix not in {".pdf", ".dwg"} and report_completed:
            status, stage, message, progress, task_id = "completed", "context_ready", "已纳入项目分析上下文", 100, None
        elif suffix not in {".pdf", ".dwg"} and pdf_task and pdf_task.get("status") == "processing":
            status, stage, message, progress, task_id = "processing", pdf_task.get("stage", "processing"), "随 PDF 分析处理中", pdf_task.get("progress", 0), pdf_task.get("taskId")
        else:
            status, stage, message, progress, task_id = "pending", "source_pending", "等待自动资料解析", 0, None
        files.append({
            "fileId": f"{project}:{path.relative_to(project_dir).as_posix()}",
            "fileName": path.name,
            "relativePath": path.relative_to(project_dir).as_posix(),
            "fileType": labels[suffix],
            "status": status,
            "stage": stage,
            "message": message,
            "progress": progress,
            "taskId": task_id,
            "actions": (["open_cad"] if is_cad and (status == "completed" or stage == "region_pending") else ["start"] if suffix in {".pdf", ".dwg"} else ["view"]),
            "isCad": is_cad,
        })
    return files


def latest_project_source_analysis(project: str) -> dict:
    project_root = project_run_root(project)
    current = CAD_FILE_QUALITY_SERVICE.get_current_run(project) or {}
    current_run_id = str(current.get("runId") or "").strip()
    candidates = [project_run_dir(project, current_run_id)] if current_run_id else []
    if project_root.is_dir():
        candidates.extend(
            path for path in sorted(project_root.iterdir(), key=lambda item: item.name, reverse=True)
            if path.is_dir() and path.name.startswith("run_") and path not in candidates
        )
    for run_dir in candidates:
        value = PROJECT_SOURCE_ANALYSIS_SERVICE.load_snapshot(run_dir)
        if value.get("sourceFiles") or value.get("excelBom") or value.get("constraints"):
            return value
    return {}


def run_directory(project: str, run_id: str = "") -> Path | None:
    report = load_project_report(project, run_id)
    candidate = report.get("artifacts", {}).get("run_dir") if isinstance(report, dict) else None
    if not candidate:
        return None
    path = Path(candidate).resolve()
    allowed_roots = (
        SETTINGS.report_dir.resolve(),
        (SETTINGS.data_dir / "project_runs").resolve(),
    )
    if not any(_is_relative_to(path, root) for root in allowed_roots):
        return None
    return path if path.is_dir() else None


def load_project_report(project: str, run_id: str = "") -> dict:
    if run_id:
        safe_project = PROJECT_SOURCE_ANALYSIS_SERVICE._safe_name(project)
        safe_run = PROJECT_SOURCE_ANALYSIS_SERVICE._safe_name(run_id)
        project_root = ROOT / ".huigongyun_data" / "project_runs" / safe_project
        targets = (
            project_root / safe_run / "final_report.json",
            project_root / safe_run / "audit-run" / "final_report.json",
            project_root / "audit_runs" / safe_run / "final_report.json",
        )
        for target in targets:
            if target.is_file():
                try:
                    return json.loads(target.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                    return {"error": "历史运行报告读取失败"}
        return {"error": "未找到指定运行结果"}
    return SERVICE.load(project)


def project_run_state(project: str, run_id: str) -> dict:
    """Return the resumable state of one explicitly selected project run."""
    if project not in project_names():
        return {"project": project, "runId": run_id, "exists": False, "status": "missing", "message": "无效项目"}

    safe_run_id = PROJECT_SOURCE_ANALYSIS_SERVICE._safe_name(run_id)
    if not safe_run_id or safe_run_id != run_id:
        return {"project": project, "runId": run_id, "exists": False, "status": "missing", "message": "无效运行标识"}

    run_dir = project_run_dir(project, safe_run_id)
    if not run_dir.is_dir():
        return {"project": project, "runId": safe_run_id, "exists": False, "status": "missing", "message": "未找到指定运行"}

    manifest = read_json_file(run_dir / "00_run_manifest.json", {})
    if not isinstance(manifest, dict):
        manifest = {}
    checkpoints = manifest.get("checkpoints")
    if not isinstance(checkpoints, dict):
        checkpoints = {}
    report = load_project_report(project, safe_run_id)
    has_final_report = isinstance(report, dict) and not report.get("error")
    stages = manifest.get("stages")
    if not isinstance(stages, list):
        stages = [
            "inventory", "source_parsing", "pdf_source", "cad_source",
            "llm_fusion", "knowledge_base", "web_research", "quote", "final_report",
        ]
    stage_names = [str(stage) for stage in stages if isinstance(stage, str)]
    completed_stages = [
        stage for stage in stage_names
        if isinstance(checkpoints.get(stage), dict) and checkpoints[stage].get("status") == "completed"
    ]
    inferred_artifacts = {
        "inventory": [run_dir / "audit-run" / "project_inventory.json"],
        "source_parsing": [
            run_dir / name
            for name in (
                "source_files.json",
                "excel_source_rows.json",
                "excel_bom.json",
                "excel_auxiliary_rows.json",
                "excel_auxiliary_constraints.json",
                "text_constraints.json",
            )
        ],
        "pdf_source": [run_dir / "pdf_bom.json"],
        "cad_source": [run_dir / "audit-run" / "cad_bom_result.json"],
        "llm_fusion": [run_dir / "audit-run" / "constrained_bom_before_postprocessing.json"],
        "knowledge_base": [run_dir / "audit-run" / "knowledge_base_result.json"],
        "web_research": [run_dir / "audit-run" / "web_research_result.json"],
        "quote": [run_dir / "audit-run" / "quote_result.json"],
        "final_report": [run_dir / "final_report.json"],
    }
    for stage, artifacts in inferred_artifacts.items():
        if stage in stage_names and stage not in completed_stages and all(path.is_file() and path.stat().st_size > 0 for path in artifacts):
            completed_stages.append(stage)
    source_analysis = PROJECT_SOURCE_ANALYSIS_SERVICE.load_snapshot(run_dir)
    source_excel = source_analysis.get("excelBom")
    source_constraints = source_analysis.get("constraints")
    source_auxiliary = source_analysis.get("excelAuxiliaryConstraints")
    pdf_rows = read_json_file(run_dir / "pdf_bom.json", {})
    cad_result = read_json_file(run_dir / "audit-run" / "cad_bom_result.json", {})
    fusion_result = read_json_file(run_dir / "audit-run" / "constrained_bom_before_postprocessing.json", {})
    cad_progress_items, _ = BOM_FUSION_SERVICE.deserialize_bom_result(cad_result)
    fusion_progress_items, _ = BOM_FUSION_SERVICE.deserialize_bom_result(fusion_result)
    progress_counts = {
        "excelBomCount": len(source_analysis.get("excelBom", {}).get("items", [])) if isinstance(source_analysis.get("excelBom"), dict) else len(source_excel) if isinstance(source_excel, list) else 0,
        "constraintCount": (
            (len(source_constraints) if isinstance(source_constraints, list) else 0)
            + (len(source_auxiliary) if isinstance(source_auxiliary, list) else 0)
        ),
        "pdfBomCount": len(pdf_rows.get("items", [])) if isinstance(pdf_rows, dict) else len(pdf_rows) if isinstance(pdf_rows, list) else 0,
        "cadBomCount": len(cad_progress_items),
        "fusionBomCount": len(fusion_progress_items),
    }
    running_stage = next(
        (stage for stage in stage_names if isinstance(checkpoints.get(stage), dict) and checkpoints[stage].get("status") == "running"),
        "",
    )
    failed_stage = next(
        (stage for stage in stage_names if isinstance(checkpoints.get(stage), dict) and checkpoints[stage].get("status") == "failed"),
        "",
    )
    failed_payload = read_json_file(run_dir / "audit-run" / "run_failed.json", {})
    if not isinstance(failed_payload, dict):
        failed_payload = {}
    failure_message = str(failed_payload.get("error") or "")
    active_task = get_task(str(manifest.get("taskId") or ""))
    task_is_running = bool(active_task and active_task.get("status") == "processing")
    if has_final_report:
        status = "completed"
        resume_stage = ""
        message = "该运行已完成，可查看最终 BOM 和报价。"
    elif running_stage and task_is_running:
        status = "running"
        resume_stage = running_stage
        message = f"该运行停留在 {running_stage} 阶段，可继续完成。"
    elif failure_message:
        status = "resumable"
        resume_stage = failed_stage or next((stage for stage in stage_names if stage not in completed_stages), "final_report")
        message = f"该运行尚未完成，可从 {resume_stage} 阶段继续。 上次中断：{failure_message}"
    else:
        status = "resumable"
        resume_stage = failed_stage or next((stage for stage in stage_names if stage not in completed_stages), "final_report")
        message = f"该运行尚未完成，可从 {resume_stage} 阶段继续。"
    return {
        "project": project,
        "runId": safe_run_id,
        "exists": True,
        "status": status,
        "completed": has_final_report,
        "hasFinalReport": has_final_report,
        "resumeStage": resume_stage,
        "failedStage": failed_stage or None,
        "message": message,
        "startedAt": manifest.get("startedAt"),
        "checkpoints": checkpoints,
        "completedStageCount": len(completed_stages),
        "stageCount": len(stage_names),
        "progressCounts": progress_counts,
        "finalReport": report if has_final_report else None,
    }


def project_run_history(project: str) -> list[dict]:
    safe_project = PROJECT_SOURCE_ANALYSIS_SERVICE._safe_name(project)
    project_root = ROOT / ".huigongyun_data" / "project_runs" / safe_project
    roots = [project_root]
    legacy_root = project_root / "audit_runs"
    if legacy_root.is_dir():
        roots.append(legacy_root)
    runs = []
    seen: set[str] = set()
    run_dirs = []
    for root in roots:
        if root.is_dir():
            run_dirs.extend(path for path in root.iterdir() if path.is_dir())
    for run_dir in sorted(run_dirs, key=lambda path: path.name, reverse=True):
        if run_dir.name in {"audit_runs", "cad_runs"} or run_dir.name in seen:
            continue
        seen.add(run_dir.name)
        state = project_run_state(project, run_dir.name)
        if not state.get("exists"):
            continue
        manifest = read_json_file(run_dir / "00_run_manifest.json", {})
        report = state.get("finalReport") if state.get("hasFinalReport") else {}
        if not isinstance(manifest, dict):
            manifest = {}
        if not isinstance(report, dict):
            report = {}
        runs.append({
            "runId": run_dir.name,
            "startedAt": manifest.get("startedAt"),
            "generatedAt": report.get("generated_at") or manifest.get("startedAt"),
            "status": state.get("status"),
            "resumeStage": state.get("resumeStage"),
            "message": state.get("message"),
            "bomCount": len(report.get("bom") or []) if isinstance(report, dict) else 0,
            "directory": str(run_dir),
        })
    return runs


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


class Handler(SimpleHTTPRequestHandler):
    def setup(self) -> None:
        super().setup()
        # Chromium may open sockets before sending an HTTP request.  Do not
        # leave such connections occupying worker threads forever.
        self.connection.settimeout(30)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        super().end_headers()

    def send_json(self, body: dict, status: int = 200) -> None:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_file(self, path: Path, content_type: str, filename: str) -> None:
        payload = path.read_bytes()
        self.send_bytes(payload, content_type, filename)

    def send_bytes(self, payload: bytes, content_type: str, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        # Header values are Latin-1 encoded by BaseHTTPRequestHandler.  Keep
        # an ASCII fallback and put the real (possibly Chinese) name in the
        # RFC 5987 filename* parameter.
        safe_name = Path(filename).name
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="download"; filename*=UTF-8\'\'{quote(safe_name)}',
        )
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.end_headers()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/cad/drawings/convert":
            self.handle_dwg_conversion()
            return
        if parsed.path == "/api/cad/regions/analyze":
            self.handle_region_analysis()
            return
        if parsed.path == "/api/cad/regions/filter":
            self.handle_region_filter()
            return
        if parsed.path == "/api/cad/runs/start":
            self.handle_cad_run_start()
            return
        if parsed.path == "/api/project-sources/analyze":
            self.handle_project_source_analysis()
            return
        if parsed.path == "/api/project-bom/start":
            self.handle_project_bom_start()
            return
        if parsed.path != "/api/requote":
            self.send_json({"error": "不支持的 POST 接口"}, 404)
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 2_000_000:
            self.send_json({"error": "请求体为空或超过 2MB"}, 400)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json({"error": "请求体必须是 UTF-8 JSON"}, 400)
            return
        project = str(payload.get("project") or "") if isinstance(payload, dict) else ""
        if project not in project_names():
            self.send_json({"error": "无效项目"}, 404)
            return
        result = SERVICE.requote(project, payload)
        self.send_json(result, 200 if not result.get("error") else 404)

    def read_cad_json(self) -> dict:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Content-Length 无效") from exc
        if content_length <= 0 or content_length > MAX_CAD_REQUEST_BYTES:
            raise ValueError("请求为空或超过 180 MB")
        if "application/json" not in self.headers.get("Content-Type", ""):
            raise ValueError("仅支持 application/json")
        payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return payload

    def handle_region_analysis(self) -> None:
        try:
            payload = self.read_cad_json()
            result = CAD_REGION_SERVICE.analyze(payload)
            project = str(payload.get("project") or "").strip()
            run_id = str(result.get("runId") or payload.get("runId") or "").strip()
            if project and run_id:
                current_run = CAD_FILE_QUALITY_SERVICE.get_current_run(project)
                if not current_run or current_run.get("runId") != run_id:
                    CAD_FILE_QUALITY_SERVICE.adopt_run(
                        project,
                        run_id,
                        drawing_name=str(payload.get("drawingName") or ""),
                    )
                drawing_name = Path(str(payload.get("drawingName") or "")).name
                quality = CAD_FILE_QUALITY_SERVICE.mark_region_generated(
                    project,
                    run_id,
                    drawing_name=drawing_name,
                )
                result["cadStatus"] = quality.get("cadStatus")
                result["usable"] = quality.get("usable")
                result["regionCount"] = quality.get("stats", {}).get("validRegionCount", 0)
            self.send_json(result)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, CadRegionError) as exc:
            self.send_json({"error": f"区域分析请求无效：{exc}"}, 400)
        except Exception as exc:
            self.send_json({"error": f"区域分析失败：{exc}"}, 500)

    def handle_dwg_conversion(self) -> None:
        try:
            self.send_json(DWG_CONVERTER_SERVICE.convert_payload(self.read_cad_json()))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, DwgConversionError) as exc:
            self.send_json({"error": f"DWG 转换请求无效：{exc}"}, 400)
        except Exception as exc:
            self.send_json({"error": f"DWG 转换失败：{exc}"}, 500)

    def handle_cad_run_start(self) -> None:
        try:
            payload = self.read_cad_json()
            project = str(payload.get("project") or "").strip()
            drawing_name = Path(str(payload.get("drawingName") or "drawing.dxf")).name
            if project not in project_names():
                raise ValueError("无效项目")
            state = CAD_FILE_QUALITY_SERVICE.start_run(project, drawing_name)
            self.send_json(state, 201)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self.send_json({"error": f"CAD 运行启动失败：{exc}"}, 400)
        except Exception as exc:
            self.send_json({"error": f"CAD 运行启动失败：{exc}"}, 500)

    def handle_project_source_analysis(self) -> None:
        try:
            payload = self.read_cad_json()
            project = str(payload.get("project") or "").strip()
            if project not in project_names():
                raise ValueError("无效项目")
            run_id = ensure_project_run(project, str(payload.get("runId") or ""))
            run_dir = project_run_dir(project, run_id)
            run_dir.mkdir(parents=True, exist_ok=True)
            manifest_path = run_dir / "00_run_manifest.json"
            if not manifest_path.is_file():
                manifest_path.write_text(
                    json.dumps(
                        {
                            "project": project,
                            "runId": run_id,
                            "startedAt": datetime.now().isoformat(timespec="seconds"),
                            "stages": list(PROJECT_RUN_STAGES),
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            result = PROJECT_SOURCE_ANALYSIS_SERVICE.analyze(
                project,
                persist=False,
                audit_dir=run_dir,
            )
            result["runId"] = run_id
            self.send_json(result)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, ProjectSourceAnalysisError) as exc:
            self.send_json({"error": f"资料分析请求无效：{exc}"}, 400)
        except Exception as exc:
            self.send_json({"error": f"资料分析失败：{exc}"}, 500)

    def handle_project_bom_start(self) -> None:
        try:
            payload = self.read_cad_json()
            project = str(payload.get("project") or "").strip()
            run_id = str(payload.get("runId") or "").strip()
            if project not in project_names():
                raise ValueError("无效项目")
            task_id = start_project_bom_task(project, run_id)
            self.send_json({"taskId": task_id, "project": project, "status": "processing"}, 202)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, CadRegionBomError, BomFusionError) as exc:
            self.send_json({"error": f"多来源 BOM 请求无效：{exc}"}, 400)
        except Exception as exc:
            self.send_json({"error": f"多来源 BOM 启动失败：{exc}"}, 500)

    def handle_region_filter(self) -> None:
        try:
            self.send_json(CAD_REGION_FILTER_SERVICE.filter(self.read_cad_json()))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, CadRegionFilterError) as exc:
            self.send_json({"error": f"Region 预筛选请求无效：{exc}"}, 400)
        except Exception as exc:
            self.send_json({"error": f"Region 预筛选失败：{exc}"}, 500)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/projects":
            self.send_json({"projects": project_names()})
            return
        if parsed.path == "/api/project-runs":
            project = query.get("project", [""])[0]
            self.send_json({"project": project, "runs": project_run_history(project)})
            return
        if parsed.path == "/api/project-run-state":
            project = query.get("project", [""])[0]
            run_id = query.get("runId", [""])[0]
            state = project_run_state(project, run_id)
            self.send_json(state, 200 if state.get("exists") else 404)
            return
        if parsed.path == "/api/project-files":
            project = query.get("project", [""])[0]
            self.send_json({"project": project, "files": project_files(project)})
            return
        if parsed.path == "/api/cad/runs/current":
            project = query.get("project", [""])[0]
            current = CAD_FILE_QUALITY_SERVICE.get_current_run(project)
            self.send_json({"project": project, "run": current})
            return
        if parsed.path == "/api/cad/runs/summary":
            project = query.get("project", [""])[0]
            self.send_json(CAD_FILE_QUALITY_SERVICE.get_run_summary_status(project))
            return
        if parsed.path == "/api/cad/drawings/file":
            project = query.get("project", [""])[0]
            drawing = Path(query.get("drawing", [""])[0]).name
            target = find_input_file(project, drawing, {".dwg", ".dxf"})
            if target and target.suffix.lower() == ".dwg":
                dxf_target = target.with_suffix(".dxf")
                if dxf_target.is_file() and dxf_target.stat().st_size > 0:
                    target = dxf_target
            if not target or not target.is_file():
                self.send_json({"error": "未找到可打开的 CAD 图纸"}, 404)
                return
            content_type = "application/dxf" if target.suffix.lower() == ".dxf" else "application/acad"
            self.send_bytes(target.read_bytes(), content_type, target.name)
            return
        if parsed.path == "/api/project-inventory":
            project = query.get("project", [""])[0]
            try:
                self.send_json(PROJECT_INVENTORY_SERVICE.inspect(project))
            except ValueError as exc:
                self.send_json({"error": str(exc)}, 404)
            except Exception as exc:
                self.send_json({"error": f"资料盘点失败：{exc}"}, 500)
            return
        if parsed.path == "/api/project-sources/latest":
            project = query.get("project", [""])[0]
            project_root = project_run_root(project)
            current = CAD_FILE_QUALITY_SERVICE.get_current_run(project) or {}
            current_run_id = str(current.get("runId") or "").strip()
            candidate_runs = [project_run_dir(project, current_run_id)] if current_run_id else []
            if project_root.is_dir():
                candidate_runs.extend(
                    path for path in sorted(project_root.iterdir(), key=lambda item: item.name, reverse=True)
                    if path.is_dir() and path.name.startswith("run_") and path not in candidate_runs
                )
            value = next(
                (
                    PROJECT_SOURCE_ANALYSIS_SERVICE.load_snapshot(path)
                    for path in candidate_runs
                    if path.is_dir()
                    and (
                        (path / "source_files.json").is_file()
                        or (path / "excel_bom.json").is_file()
                        or (path / "text_constraints.json").is_file()
                    )
                ),
                {},
            )
            if not value:
                self.send_json({"error": "尚未生成资料分析结果"}, 404)
                return
            self.send_json(value)
            return
        if parsed.path == "/api/project-bom/latest":
            project = query.get("project", [""])[0]
            result = BOM_FUSION_SERVICE.load(project)
            self.send_json(result if result else {"error": "尚未生成融合 BOM"}, 200 if result else 404)
            return
        if parsed.path == "/api/tasks/start":
            project = query.get("project", [""])[0]
            file_name = query.get("file", [""])[0]
            run_id = query.get("runId", [""])[0]
            path = find_input_file(project, file_name)
            if not path:
                self.send_json({"error": "未找到输入文件"}, 404)
                return
            if path.suffix.lower() == ".pdf":
                task_id, effective_run_id = start_pdf_task(project, path, run_id)
            elif path.suffix.lower() == ".dwg":
                task_id = start_dwg_task(project, path)
                effective_run_id = ""
            else:
                self.send_json({"error": "当前文件类型暂不支持独立启动任务"}, 400)
                return
            self.send_json(
                {
                    "taskId": task_id,
                    "runId": effective_run_id or None,
                    "message": "任务已启动",
                },
                202,
            )
            return
        if parsed.path == "/api/tasks/status":
            task_id = query.get("taskId", [""])[0]
            task = get_task(task_id)
            if not task:
                self.send_json({"error": "任务不存在或后端已重启"}, 404)
                return
            self.send_json(task)
            return
        if parsed.path == "/api/report":
            project = query.get("project", [""])[0]
            run_id = query.get("runId", [""])[0]
            self.send_json(load_project_report(project, run_id))
            return
        if parsed.path == "/api/cabinets":
            project = query.get("project", [""])[0]
            run_id = query.get("runId", [""])[0]
            run_dir = run_directory(project, run_id)
            run_report = load_project_report(project, run_id)
            quote_summaries = {}
            if isinstance(run_report, dict):
                quote = run_report.get("quote")
                if isinstance(quote, dict):
                    quote_summaries = {
                        str(row.get("cabinet_id") or ""): row
                        for row in quote.get("cabinet_summaries", [])
                        if isinstance(row, dict) and row.get("cabinet_id")
                    }
                if not quote_summaries:
                    final_quote = read_json_file(run_dir / "audit-run" / "final_quote.json", {}) if run_dir else {}
                    if isinstance(final_quote, dict):
                        quote_summaries = {
                            str(row.get("cabinet_id") or ""): row
                            for row in final_quote.get("cabinet_summaries", [])
                            if isinstance(row, dict) and row.get("cabinet_id")
                        }
            result_path = run_dir / "cabinets" / "cabinet_results.json" if run_dir else None
            view_path = run_dir / "audit-run" / "cabinet_views.json" if run_dir else None
            if view_path and view_path.is_file():
                views = read_json_file(view_path, [])
                if isinstance(views, list):
                    self.send_json({"cabinets": views})
                    return
            if not result_path or not result_path.is_file():
                fusion_path = run_dir / "constrained_bom.json" if run_dir else None
                fusion = read_json_file(fusion_path, {}) if fusion_path and fusion_path.is_file() else {}
                cabinet_rows = fusion.get("cabinets") if isinstance(fusion, dict) else []
                item_rows = fusion.get("items") if isinstance(fusion, dict) else []
                if not isinstance(cabinet_rows, list) or not isinstance(item_rows, list):
                    self.send_json({"cabinets": []})
                    return
                cabinets = []
                for row in cabinet_rows:
                    if not isinstance(row, dict):
                        continue
                    cabinet_id = str(row.get("cabinet_id") or "")
                    items = _cabinet_display_items([
                        item for item in item_rows
                        if isinstance(item, dict) and item.get("cabinet_id") == cabinet_id
                    ])
                    cabinets.append({
                        "cabinet_id": cabinet_id,
                        "cabinet_no": row.get("cabinet_no") or "待确认柜号",
                        "cabinet_name": row.get("cabinet_name") or cabinet_display_name(row.get("cabinet_no"), row.get("cabinet_name")),
                        "cabinet_quantity": row.get("cabinet_quantity"),
                        "cabinet_type": row.get("cabinet_type"),
                        "cabinet_specification": row.get("cabinet_specification"),
                        "bom_count": len(items),
                        "unit_price": quote_summaries.get(cabinet_id, {}).get("unit_price"),
                        "total_price": quote_summaries.get(cabinet_id, {}).get("total_price"),
                        "price_needs_confirmation": quote_summaries.get(cabinet_id, {}).get("needs_confirmation"),
                        "items": items,
                    })
                self.send_json({"cabinets": cabinets})
                return
            rows = json.loads(result_path.read_text(encoding="utf-8"))
            cabinets = []
            for row in rows:
                cabinet_no = str(row.get("cabinet_no") or "")
                cabinet_dir = run_dir / "cabinets" / cabinet_no
                if not cabinet_no or not cabinet_dir.is_dir():
                    continue
                bom_name = "05_bom.json" if (cabinet_dir / "05_bom.json").is_file() else "04_bom.json"
                image_path = cabinet_dir / "01_cabinet_crop.png"
                cabinets.append({
                    "cabinet_id": row.get("cabinet_id"),
                    "cabinet_no": cabinet_no,
                    "cabinet_name": row.get("cabinet_name") or cabinet_display_name(cabinet_no, row.get("cabinet_name")),
                    "cabinet_quantity": row.get("cabinet_quantity"),
                    "cabinet_type": row.get("cabinet_type"),
                    "cabinet_specification": row.get("cabinet_specification"),
                    "bom_count": len(row.get("bom") or []),
                    "unit_price": quote_summaries.get(str(row.get("cabinet_id") or ""), {}).get("unit_price"),
                    "total_price": quote_summaries.get(str(row.get("cabinet_id") or ""), {}).get("total_price"),
                    "price_needs_confirmation": quote_summaries.get(str(row.get("cabinet_id") or ""), {}).get("needs_confirmation"),
                    "items": _cabinet_display_items(row.get("bom")) if isinstance(row.get("bom"), list) else None,
                    "error": row.get("error"),
                    "image_url": f"/api/cabinet-file?project={quote(project)}&runId={quote(run_id)}&cabinet={quote(cabinet_no)}&name=01_cabinet_crop.png" if image_path.is_file() else "",
                    "raw_url": f"/api/cabinet-file?project={quote(project)}&runId={quote(run_id)}&cabinet={quote(cabinet_no)}&name=02_multimodal_raw_description.txt",
                    "bom_url": f"/api/cabinet-file?project={quote(project)}&runId={quote(run_id)}&cabinet={quote(cabinet_no)}&name={quote(bom_name)}",
                })
            self.send_json({"cabinets": cabinets})
            return
        if parsed.path == "/api/analyse":
            project = query.get("project", [""])[0]
            pdf_path = find_pdf(project)
            if not pdf_path:
                self.send_json({"error": "没有找到项目 PDF 输入文件"}, 404)
                return
            self.send_json(SERVICE.analyze(project, pdf_path).to_dict(include_pricing=False))
            return
        if parsed.path == "/api/cabinet-file":
            project = query.get("project", [""])[0]
            cabinet = query.get("cabinet", [""])[0]
            name = query.get("name", [""])[0]
            allowed = {"01_cabinet_crop.png", "02_multimodal_raw_description.txt", "03_bom_prompt.txt", "03_text_bom_response.txt", "04_text_bom_response.txt", "04_text_bom_request_diagnostics.txt", "04_bom.json", "05_bom.json"}
            if not cabinet or name not in allowed:
                self.send_json({"error": "无效的柜体文件请求"}, 400)
                return
            run_id = query.get("runId", [""])[0]
            run_dir = run_directory(project, run_id)
            target = run_dir / "cabinets" / cabinet / name if run_dir else None
            if not target or not target.is_file():
                self.send_json({"error": "未找到柜体结果文件"}, 404)
                return
            content_type = "image/png" if name.endswith(".png") else "application/json; charset=utf-8" if name.endswith(".json") else "text/plain; charset=utf-8"
            self.send_file(target, content_type, name)
            return
        if parsed.path == "/api/export/json":
            project = query.get("project", [""])[0]
            run_id = query.get("runId", [""])[0]
            payload = json.dumps(load_project_report(project, run_id), ensure_ascii=False, indent=2).encode("utf-8")
            self.send_bytes(payload, "application/json; charset=utf-8", f"{project or 'bom'}_report.json")
            return
        if parsed.path == "/api/export/csv":
            project = query.get("project", [""])[0]
            run_id = query.get("runId", [""])[0]
            target = SERVICE.csv_path(project)
            if run_id:
                history_csv = run_directory(project, run_id) / "项目BOM.csv" if run_directory(project, run_id) else None
                target = history_csv if history_csv and history_csv.is_file() else target
            if not target.exists():
                self.send_json({"error": "尚未生成 BOM 表格"}, 404)
                return
            payload = target.read_bytes()
            self.send_bytes(payload, "text/csv; charset=utf-8", f"{project or 'bom'}_bom.csv")
            return
        if parsed.path == "/api/export/excel":
            project = query.get("project", [""])[0]
            run_id = query.get("runId", [""])[0]
            run_dir = run_directory(project, run_id)
            # Current reports use ``项目BOM.xlsx`` while older runs may use
            # ``<project>_BOM.xlsx``.  Accept both naming conventions.
            candidates = []
            if run_dir:
                preferred = run_dir / "项目BOM.xlsx"
                if preferred.is_file():
                    candidates.append(preferred)
                pdf_source = run_dir / "PDF图纸BOM.xlsx"
                if pdf_source.is_file() and pdf_source not in candidates:
                    candidates.append(pdf_source)
                candidates.extend(
                    path for path in sorted(run_dir.glob("*_BOM.xlsx"))
                    if path not in candidates
                )
            if not candidates:
                self.send_json({"error": "尚未生成项目 Excel"}, 404)
                return
            self.send_file(candidates[0], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", candidates[0].name)
            return
        return super().do_GET()


def main() -> int:
    host = os.getenv("HUIGONGYUN_HOST", "127.0.0.1")
    try:
        port = int(os.getenv("HUIGONGYUN_PORT", "8765"))
    except ValueError:
        print("启动失败：HUIGONGYUN_PORT 必须是整数。", file=sys.stderr, flush=True)
        return 2

    try:
        server = AppServer((host, port), Handler)
    except OSError as exc:
        reason = "端口已被其他进程占用" if exc.errno in {48, 98, 10048} else str(exc)
        print(
            f"启动失败：无法监听 http://{host}:{port}（{reason}）。\n"
            "请先关闭旧服务，再重新运行 python app.py。",
            file=sys.stderr,
            flush=True,
        )
        return 1

    print(f"慧工云 BOM 服务已启动: http://{host}:{port}", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\n慧工云 BOM 服务已停止。", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
