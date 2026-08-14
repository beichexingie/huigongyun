from __future__ import annotations

from datetime import datetime
import json
import re
import uuid
from pathlib import Path
from typing import Any


class CadFileQualityService:
    """Validate CAD usability from an actual parsed DXF artifact."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or Path.cwd()).resolve()

    def start_run(self, project: str, drawing_name: str) -> dict[str, Any]:
        safe_project = self._safe_name(project)
        run_id = f"run_{datetime.now().strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:8]}"
        run_root = self._run_dir(project, run_id)
        run_root.mkdir(parents=True, exist_ok=True)
        state_path = self._current_run_path(project)
        state = {
            "project": project,
            "drawingName": drawing_name,
            "runId": run_id,
            "startedAt": datetime.now().isoformat(timespec="seconds"),
            "status": "region_pending",
        }
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return state

    def get_current_run(self, project: str) -> dict[str, Any] | None:
        path = self._current_run_path(project)
        if not path.is_file():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None

    def get_run_summary_status(self, project: str) -> dict[str, Any]:
        current = self.get_current_run(project)
        result: dict[str, Any] = {
            "project": project,
            "run": current,
            "regionCount": 0,
            "validRegionCount": 0,
            "textRegionCount": 0,
            "prefilters": {},
        }
        if not current or not current.get("runId"):
            return result
        run_dir = self._run_dir(project, str(current["runId"]))
        summary_path = run_dir / "run_summary.json"
        result["runSummaryPath"] = str(summary_path) if summary_path.is_file() else None
        if summary_path.is_file():
            try:
                summary = json.loads(summary_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                summary = {}
            images = summary.get("images", []) if isinstance(summary, dict) else []
            if isinstance(images, list):
                result["regionCount"] = len(images)
                for image in images:
                    if not isinstance(image, dict):
                        continue
                    image_id = str(image.get("imageId") or "").strip()
                    image_file = str(image.get("imageFile") or "").strip()
                    region_dir = (run_dir / image_file).parent if image_file else run_dir / "regions" / image_id
                    image_path = run_dir / image_file if image_file else region_dir / "region.png"
                    text_path = region_dir / "region_text.json"
                    if image_path.is_file() and image_path.stat().st_size > 0 and text_path.is_file():
                        try:
                            region_data = json.loads(text_path.read_text(encoding="utf-8"))
                        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                            region_data = {}
                        text = region_data.get("text") if isinstance(region_data, dict) else None
                        has_region_text = isinstance(text, list)
                        has_text = has_region_text and any(str(value).strip() for value in text)
                        if has_region_text:
                            result["validRegionCount"] += 1
                            if has_text:
                                result["textRegionCount"] += 1
        path = run_dir / "region_prefilter_llm.json"
        if path.is_file():
            try:
                prefilter = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                prefilter = None
            if isinstance(prefilter, dict):
                result["prefilters"]["llm"] = {
                    "count": int(prefilter.get("count", 0) or 0),
                    "outputPath": str(path),
                    "generatedAt": prefilter.get("generatedAt"),
                }
        return result

    def mark_region_generated(
        self,
        project: str,
        run_id: str,
        *,
        drawing_name: str = "",
    ) -> dict[str, Any]:
        """Mark a run usable without reparsing the source DXF.

        Region analysis already validated and persisted the selected entities.
        Re-reading a large DXF after every region would make a batch run scale
        linearly with the full drawing parser cost, so this method only reads
        the lightweight run summary written by the region service.
        """
        run_dir = self._run_dir(project, run_id)
        summary_path = run_dir / "run_summary.json"
        region_count = 0
        if summary_path.is_file():
            try:
                summary = json.loads(summary_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                summary = {}
            if isinstance(summary, dict) and isinstance(summary.get("images"), list):
                region_count = len(summary["images"])

        state = self.update_run(
            project,
            run_id,
            drawingName=drawing_name,
            status="content_ready" if region_count > 0 else "region_pending",
            regionCount=region_count,
            validRegionCount=region_count,
        )
        return {
            "project": project,
            "run": state,
            "regionCount": region_count,
            "validRegionCount": region_count,
            "textRegionCount": 0,
            "usable": region_count > 0,
            "quality": "content_verified" if region_count > 0 else "parser_ready_no_content",
            "cadStatus": "content_ready" if region_count > 0 else "region_pending",
            "stage": "region_generated" if region_count > 0 else "region_pending",
            "message": (
                f"已生成 {region_count} 个 Region，可进入后续处理"
                if region_count > 0
                else "尚未生成有效 Region 内容"
            ),
        }

    def update_run(self, project: str, run_id: str, **values: Any) -> dict[str, Any]:
        state = self.get_current_run(project) or {"project": project, "runId": run_id}
        if state.get("runId") != run_id:
            return state
        state.update(values)
        path = self._current_run_path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return state

    def adopt_run(self, project: str, run_id: str, drawing_name: str = "") -> dict[str, Any]:
        current = self.get_current_run(project)
        state = {
            "project": project,
            "drawingName": drawing_name,
            "runId": run_id,
            "startedAt": (current or {}).get("startedAt") or datetime.now().isoformat(timespec="seconds"),
            "status": "region_pending",
        }
        path = self._current_run_path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return state

    def inspect_pair(
        self,
        dwg_path: Path | None,
        dxf_path: Path | None,
        *,
        project: str | None = None,
        drawing_name: str | None = None,
    ) -> dict[str, Any]:
        base = {
            "usable": False,
            "quality": "unknown",
            "cadStatus": "not_processed",
            "stage": "not_processed",
            "message": "尚未完成 CAD 转换和解析，暂不能判断文件是否可用",
            "parser": "ezdxf",
            "checkedAt": None,
            "dxfPath": str(dxf_path) if dxf_path and dxf_path.is_file() else None,
            "stats": {
                "layoutCount": 0,
                "entityCount": 0,
                "nonEmptyLayoutCount": 0,
                "regionRunCount": 0,
                "validRegionCount": 0,
            },
        }
        if dxf_path is None or not dxf_path.is_file():
            if dwg_path and dwg_path.is_file():
                base["quality"] = "not_processed"
                base["cadStatus"] = "pending"
                base["stage"] = "conversion_pending"
            return base

        result = self.inspect_dxf(dxf_path, base=base)
        if not result.get("usable"):
            return result
        if not project:
            return self._parser_ready(result)
        return self.inspect_region_content(
            project,
            drawing_name=drawing_name or dxf_path.name,
            run_id=(self.get_current_run(project) or {}).get("runId"),
            base=result,
        )

    def inspect_region_content(
        self,
        project: str,
        *,
        drawing_name: str | None = None,
        run_id: str | None = None,
        base: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        result = dict(base or {})
        project_root = self._project_root(project)
        if run_id:
            run_summaries = [
                project_root / run_id / "cad-run" / "run_summary.json",
                project_root / run_id / "run_summary.json",
                project_root / "cad_runs" / run_id / "run_summary.json",
                project_root / "audit_runs" / run_id / "cad-run" / "run_summary.json",
            ]
            run_summaries = [path for path in run_summaries if path.is_file()]
        else:
            run_summaries = []
        valid_regions: list[dict[str, Any]] = []
        for summary_path in run_summaries:
            try:
                import json

                summary = json.loads(summary_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(summary, dict):
                continue
            summary_drawing = str(summary.get("drawingName") or "")
            if drawing_name and summary_drawing and not self._same_drawing_name(summary_drawing, drawing_name):
                continue
            images = summary.get("images")
            if not isinstance(images, list):
                continue
            run_dir = summary_path.parent
            for image in images:
                if not isinstance(image, dict) or not str(image.get("imageId") or "").strip():
                    continue
                image_file = str(image.get("imageFile") or "").strip()
                image_path = (run_dir / image_file).resolve() if image_file else None
                region_dir = image_path.parent if image_path else run_dir / "regions" / str(image["imageId"])
                text_path = region_dir / "region_text.json"
                if not image_path or not image_path.is_file() or image_path.stat().st_size <= 0 or not text_path.is_file():
                    continue
                try:
                    region_data = json.loads(text_path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if not isinstance(region_data, dict):
                    continue
                text = region_data.get("text")
                has_region_text = isinstance(text, list)
                has_text = has_region_text and any(str(value).strip() for value in text)
                if has_region_text:
                    valid_regions.append(
                        {
                            "imageId": image["imageId"],
                            "runId": summary.get("runId"),
                            "imagePath": str(image_path),
                            "textPath": str(text_path),
                        }
                    )
        result.setdefault("stats", {})["regionRunCount"] = len(run_summaries)
        result["stats"]["validRegionCount"] = len(valid_regions)
        result["regions"] = valid_regions[:100]
        if valid_regions:
            result.update(
                {
                    "usable": True,
                    "quality": "content_verified",
                    "cadStatus": "content_ready",
                    "stage": "region_generated",
                    "message": f"已生成 {len(valid_regions)} 个有效 Region，可进入后续处理",
                }
            )
            if run_id:
                self.update_run(project, run_id, status="content_ready", regionCount=len(valid_regions), validRegionCount=len(valid_regions))
            return result
        result.update(
            {
                "usable": False,
                "quality": "parser_ready_no_content",
                "cadStatus": "region_pending",
                "stage": "region_pending",
                "message": "CAD 结构可读取，但尚未生成有效 Region 内容，暂不能作为可用资料",
            }
        )
        if run_id:
            self.update_run(project, run_id, status="region_pending", regionCount=0, validRegionCount=0)
        return result

    def inspect_dxf(self, dxf_path: Path, *, base: dict[str, Any] | None = None) -> dict[str, Any]:
        result = dict(base or {})
        result.setdefault("parser", "ezdxf")
        result["checkedAt"] = datetime.now().isoformat(timespec="seconds")
        result["dxfPath"] = str(dxf_path)
        try:
            import ezdxf

            document = ezdxf.readfile(dxf_path)
            layouts = list(document.layouts)
            entity_count = 0
            non_empty_layout_count = 0
            layout_stats = []
            for layout in layouts:
                count = sum(1 for _ in layout)
                entity_count += count
                if count:
                    non_empty_layout_count += 1
                layout_stats.append({"name": layout.name, "entityCount": count})
            stats = {
                "layoutCount": len(layouts),
                "entityCount": entity_count,
                "nonEmptyLayoutCount": non_empty_layout_count,
                "layouts": layout_stats,
                "version": str(getattr(document, "acadver", "")),
            }
            result["stats"] = stats
            if not layouts:
                return self._failed(result, "unusable", "DXF 中没有有效布局")
            if entity_count <= 0:
                return self._failed(result, "unusable", "DXF 布局存在，但没有可解析实体")
            result.update(
                {
                    "usable": True,
                    "quality": "verified_by_parser",
                    "cadStatus": "ready",
                    "stage": "dxf_and_database_ready",
                    "message": "DXF 已成功解析，存在有效布局和实体，可打开 CAD Viewer",
                }
            )
            return result
        except ImportError:
            return self._failed(result, "check_failed", "缺少 ezdxf，无法验证 DXF 结构")
        except Exception as exc:
            return self._failed(result, "unusable", f"DXF 无法正常解析：{exc}")

    @staticmethod
    def _parser_ready(result: dict[str, Any]) -> dict[str, Any]:
        result.update(
            {
                "usable": False,
                "quality": "parser_ready_no_content",
                "cadStatus": "region_pending",
                "stage": "region_pending",
                "message": "CAD 结构可读取，但尚未生成有效 Region 内容，暂不能作为可用资料",
            }
        )
        return result

    @staticmethod
    def _failed(result: dict[str, Any], quality: str, message: str) -> dict[str, Any]:
        result.update(
            {
                "usable": False,
                "quality": quality,
                "cadStatus": "failed",
                "stage": "validation_failed",
                "message": message,
            }
        )
        return result

    @staticmethod
    def _safe_name(value: str) -> str:
        import re

        return re.sub(r"[<>:\"/\\|?*]", "_", value.strip()) or "unknown"

    @staticmethod
    def _same_drawing_name(left: str, right: str) -> bool:
        left_path = Path(left)
        right_path = Path(right)
        return left_path.name.lower() == right_path.name.lower() or left_path.stem.lower() == right_path.stem.lower()

    def _current_run_path(self, project: str) -> Path:
        return self._project_root(project) / "current_run.json"

    def _project_root(self, project: str) -> Path:
        return self.root / ".huigongyun_data" / "project_runs" / self._safe_name(project)

    def _run_dir(self, project: str, run_id: str) -> Path:
        return self._project_root(project) / self._safe_name(run_id) / "cad-run"
