from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.settings import Settings
from services.constrained_bom_fusion_service import ConstrainedBomFusionService
from services.report_service import AnalysisService


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return default


def find_project_b_run(root: Path, run_id: str = "") -> Path:
    project_runs = root / ".huigongyun_data" / "project_runs"
    projects = [path for path in project_runs.iterdir() if path.is_dir() and "B" in path.name]
    if not projects:
        raise FileNotFoundError("未找到项目B的 project_runs 目录")
    project_dir = max(projects, key=lambda path: path.stat().st_mtime)
    runs = [path for path in project_dir.iterdir() if path.is_dir() and path.name.startswith("run_")]
    if run_id:
        selected = project_dir / run_id
        if not selected.is_dir():
            raise FileNotFoundError(f"指定 run 不存在: {selected}")
        return selected
    if not runs:
        raise FileNotFoundError(f"项目B没有 run 目录: {project_dir}")
    return max(runs, key=lambda path: path.stat().st_mtime)


def load_source_bom(service: ConstrainedBomFusionService, run_dir: Path):
    excel_payload = read_json(run_dir / "excel_bom.json", {})
    if isinstance(excel_payload, dict) and (excel_payload.get("items") or excel_payload.get("cabinets")):
        excel_items, excel_cabinets = service.deserialize_bom_result(excel_payload)
    else:
        excel_items = service.deserialize_items(read_json(run_dir / "excel_bom_items.json", []))
        excel_cabinets = service.deserialize_cabinets(read_json(run_dir / "excel_cabinets.json", []))
    if not excel_items:
        legacy_source = read_json(run_dir / "source_analysis.json", {})
        if isinstance(legacy_source, dict):
            legacy_payload = legacy_source.get("excelBom")
            if isinstance(legacy_payload, dict):
                excel_items, excel_cabinets = service.deserialize_bom_result(legacy_payload)
            else:
                excel_items = service.deserialize_items(legacy_payload)
                excel_cabinets = service.deserialize_cabinets(legacy_source.get("excelCabinets"))

    cad_dir = run_dir / "cad-run"
    cad_payload = read_json(cad_dir / "cad_region_bom.json", {})
    cad_items, cad_cabinets = service.deserialize_source_cabinets(
        cad_payload.get("cabinets") if isinstance(cad_payload, dict) else []
    )
    if not cad_items:
        legacy_payload = read_json(cad_dir / "cad_cabinet_results.json", [])
        cad_items, cad_cabinets = service.deserialize_source_cabinets(legacy_payload)
    if not cad_items and isinstance(cad_payload, dict):
        legacy_items = service.deserialize_items(cad_payload.get("items"))
        cad_items, inferred_cabinets = service.split_cabinet_records(legacy_items)
        cad_cabinets = service.deserialize_cabinets(cad_payload.get("cabinets")) or inferred_cabinets

    if not excel_items:
        raise ValueError("Excel BOM 为空")
    if not cad_items:
        raise ValueError("CAD BOM 为空")
    return excel_items, excel_cabinets, cad_items, cad_cabinets


def main() -> int:
    parser = argparse.ArgumentParser(description="使用当前 BOM 融合逻辑测试项目B的 Excel + CAD BOM")
    parser.add_argument("--run-id", default="", help="指定项目B的 run，例如 run_20260814T190306_cc0e2334")
    parser.add_argument("--output-dir", default=".huigongyun_data/bom_fusion_tests/project_b_excel_cad", help="测试输出目录")
    args = parser.parse_args()

    root = ROOT
    settings = Settings.load(root)
    report_service = AnalysisService(settings)
    fusion_service = ConstrainedBomFusionService(root, text_client_factory=lambda: report_service._clients()[1])
    run_dir = find_project_b_run(root, args.run_id)
    excel_items, excel_cabinets, cad_items, cad_cabinets = load_source_bom(fusion_service, run_dir)

    output_dir = (root / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"测试 run: {run_dir.name}")
    print(f"Excel: {len(excel_items)} items, {len(excel_cabinets)} cabinets")
    print(f"CAD: {len(cad_items)} items, {len(cad_cabinets)} cabinets")

    def progress(stage: str, message: str, percent: int) -> None:
        print(f"[{percent:3d}%] {stage}: {message}", flush=True)

    result = fusion_service.fuse(
        project="项目B_Excel_CAD_融合测试",
        excel_items=excel_items,
        pdf_items=[],
        cad_items=cad_items,
        constraints=[],
        progress=progress,
        audit_dir=output_dir / "audit-run",
        excel_cabinets=excel_cabinets,
        pdf_cabinets=[],
        cad_cabinets=cad_cabinets,
    )
    (output_dir / "test_input_summary.json").write_text(
        json.dumps(
            {
                "sourceRun": str(run_dir),
                "excelItems": len(excel_items),
                "excelCabinets": len(excel_cabinets),
                "cadItems": len(cad_items),
                "cadCabinets": len(cad_cabinets),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (output_dir / "fusion_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"融合完成: {output_dir}")
    print(f"融合柜体: {result.get('cabinetCount', 0)}")
    print(f"融合物料: {result.get('bomCount', 0)}")
    print(f"自动匹配柜体: {result.get('autoMatchedCabinetCount', 0)}")
    print(f"待复核柜体: {result.get('reviewCabinetCount', 0)}")
    print("柜体数量:")
    for cabinet in result.get("cabinets", []):
        print(
            f"  {cabinet.get('cabinet_no')} -> {cabinet.get('cabinet_quantity')} "
            f"({cabinet.get('quantity_source')}, {cabinet.get('quantity_scope')}, "
            f"conflict={cabinet.get('quantity_conflict')})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
