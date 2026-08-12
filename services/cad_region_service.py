from __future__ import annotations

import base64
import binascii
import json
import re
import threading
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path
from typing import Any


MAX_REGION_ENTITIES = 20_000
LOW_VOLTAGE_CABINET_TERMS = {
    "\u4f4e\u538b\u6210\u5957": 12,
    "\u4f4e\u538b\u914d\u7535": 12,
    "\u914d\u7535\u67dc": 12,
    "\u914d\u7535\u7bb1": 11,
    "\u63a7\u5236\u67dc": 11,
    "\u52a8\u529b\u67dc": 11,
    "\u5f00\u5173\u67dc": 11,
    "\u4f4e\u538b\u67dc": 12,
    "\u7535\u5bb9\u67dc": 10,
    "\u8865\u507f\u67dc": 10,
    "\u8fdb\u7ebf\u67dc": 10,
    "\u51fa\u7ebf\u67dc": 10,
    "\u8054\u7edc\u67dc": 10,
    "\u8ba1\u91cf\u67dc": 9,
    "\u9988\u7ebf\u67dc": 10,
    "\u67dc\u4f53": 8,
    "\u67dc": 5,
    "\u7bb1": 4,
    "\u76d8": 4,
    "\u65ad\u8def\u5668": 7,
    "\u5851\u58f3\u65ad\u8def\u5668": 9,
    "\u6846\u67b6\u65ad\u8def\u5668": 9,
    "\u5fae\u578b\u65ad\u8def\u5668": 8,
    "\u7a7a\u6c14\u5f00\u5173": 7,
    "\u9694\u79bb\u5f00\u5173": 7,
    "\u8d1f\u8377\u5f00\u5173": 7,
    "\u63a5\u89e6\u5668": 7,
    "\u70ed\u7ee7\u7535\u5668": 7,
    "\u7ee7\u7535\u5668": 6,
    "\u7194\u65ad\u5668": 6,
    "\u907f\u96f7\u5668": 6,
    "\u6d6a\u6d8c\u4fdd\u62a4\u5668": 8,
    "\u7535\u6d41\u4e92\u611f\u5668": 7,
    "\u7535\u538b\u4e92\u611f\u5668": 7,
    "\u4e92\u611f\u5668": 5,
    "\u7535\u80fd\u8868": 6,
    "\u591a\u529f\u80fd\u8868": 7,
    "\u7535\u5bb9\u5668": 6,
    "\u7535\u6297\u5668": 6,
    "\u6bcd\u7ebf": 6,
    "\u6bcd\u6392": 6,
    "\u7535\u7f06": 5,
    "\u7535\u7f06\u8fdb\u7ebf": 7,
    "\u56de\u8def": 5,
    "\u8fdb\u7ebf": 5,
    "\u51fa\u7ebf": 5,
    "\u9988\u7ebf": 5,
    "\u8054\u7edc": 5,
    "\u7535\u673a": 5,
    "\u7535\u52a8\u673a": 6,
    "\u53d8\u9891\u5668": 7,
    "\u8f6f\u542f\u52a8\u5668": 7,
    "PLC": 6,
    "UPS": 6,
    "MCCB": 8,
    "ACB": 8,
    "MCB": 7,
    "SPD": 7,
}
ARCHITECTURAL_TERMS = {
    "WALL": 3,
    "WINDOW": 3,
    "AXIS": 3,
    "STAIR": 3,
    "CURTENWALL": 3,
    "\u5e55\u5899": 3,
    "\u5899": 2,
    "\u95e8": 2,
    "\u7a97": 2,
    "\u623f\u95f4": 2,
    "\u5efa\u7b51": 3,
    "\u8f74\u7ebf": 3,
}



class CadRegionError(ValueError):
    pass


class CadRegionService:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.output_root = self.root / ".huigongyun_data" / "cad_regions"
        self._dxf_cache_lock = threading.RLock()
        self._dxf_cache_path: Path | None = None
        self._dxf_cache_signature: tuple[int, int] | None = None
        self._dxf_cache_entries: list[dict[str, Any]] = []

    def analyze(self, payload: dict[str, Any]) -> dict[str, Any]:
        region_id = self._safe_name(str(payload.get("regionId") or ""), "region")
        project = str(payload.get("project") or "").strip()
        run_id = self._safe_name(str(payload.get("runId") or ""), "run")
        if run_id == "run":
            run_id = self._create_run_id()
        drawing_name = Path(str(payload.get("drawingName") or "drawing.dxf")).name
        layout_name = str(payload.get("layoutName") or "").strip() or None
        bounds = self._parse_bounds(payload.get("bounds"))
        client_entities = payload.get("entities")
        if not isinstance(client_entities, list):
            raise CadRegionError("entities 必须是数组")
        if len(client_entities) > MAX_REGION_ENTITIES:
            raise CadRegionError("区域图元数量过多，请缩小框选范围")

        project_dir = self.output_root / self._safe_name(project, "unassigned")
        run_dir = project_dir / run_id
        artifact_dir = run_dir / "regions" / region_id
        artifact_dir.mkdir(parents=True, exist_ok=True)
        image_path = artifact_dir / "region.png"
        client_json_path = artifact_dir / "client_region.json"
        server_json_path = artifact_dir / "server_region.json"

        image_path.write_bytes(self._decode_image(payload.get("imageDataUrl")))
        client_payload = {key: value for key, value in payload.items() if key != "imageDataUrl"}
        client_json_path.write_text(
            json.dumps(client_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        drawing_path = self._find_drawing(project, drawing_name)
        server_entities: list[dict[str, Any]] = []
        extraction_warning = ""
        if drawing_path and drawing_path.suffix.lower() == ".dxf":
            try:
                server_entities = self._extract_dxf_region(drawing_path, bounds, layout_name)
            except Exception as exc:
                extraction_warning = f"服务端 DXF 提取失败：{exc}"
        elif drawing_path:
            extraction_warning = "服务端结构化提取当前仅处理 DXF，请先将 DWG 转换为 DXF"
        else:
            extraction_warning = "未在项目输入资料中找到同名 DXF，已保存浏览器提取结果"

        summary = self._summarize_entities(server_entities or client_entities)
        extracted_entities = server_entities or client_entities
        region_text = self._extract_region_text(extracted_entities)
        quote_relevance = self._score_region_relevance(extracted_entities, region_text)
        server_result = {
            "runId": run_id,
            "regionId": region_id,
            "drawingPath": str(drawing_path) if drawing_path else None,
            "bounds": bounds,
            "entities": server_entities,
            "summary": summary,
            "text": region_text,
            "quoteRelevance": quote_relevance,
            "warning": extraction_warning or None,
        }
        server_json_path.write_text(
            json.dumps(server_result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        run_summary_path = run_dir / "run_summary.json"
        self._update_run_summary(
            run_summary_path,
            project=project,
            run_id=run_id,
            drawing_name=drawing_name,
            layout_name=layout_name,
            region_id=region_id,
            artifact_dir=artifact_dir,
            region_text=region_text,
            quote_relevance=quote_relevance,
        )

        return {
            "runId": run_id,
            "regionId": region_id,
            "entityCount": len(client_entities),
            "serverEntityCount": len(server_entities),
            "artifactDirectory": str(artifact_dir),
            "runSummaryPath": str(run_summary_path),
            "text": region_text,
            "message": extraction_warning or "区域图片与结构化图元已保存",
            "summary": server_result["summary"],
        }

    @classmethod
    def _score_region_relevance(
        cls,
        entities: list[dict[str, Any]],
        region_text: list[str],
    ) -> float:
        searchable_parts: list[str] = list(region_text)
        entity_types: Counter[str] = Counter()
        for entity in entities:
            if not isinstance(entity, dict):
                continue
            entity_types[str(entity.get("type") or "").upper()] += 1
            for key in ("layer", "blockName", "sourceVersion"):
                value = str(entity.get(key) or "").strip()
                if value:
                    searchable_parts.append(value)
            attributes = entity.get("attributes")
            if isinstance(attributes, dict):
                searchable_parts.extend(str(value) for value in attributes.values())
        searchable = " ".join(searchable_parts).upper()
        positive_score = sum(weight for term, weight in LOW_VOLTAGE_CABINET_TERMS.items() if term.upper() in searchable)
        architectural_score = sum(weight for term, weight in ARCHITECTURAL_TERMS.items() if term.upper() in searchable)
        typed_score = min(18.0, entity_types.get("INSERT", 0) * 0.35 + entity_types.get("TEXT", 0) * 0.08 + entity_types.get("MTEXT", 0) * 0.12)
        electrical_pattern_score = 0.0
        if re.search(r"\b(?:QF|KM|KA|KT|FU|FR|SB|SA|HL|MCCB|ACB|MCB|SPD)[-_ ]?[0-9A-Z\u4e00-\u9fff]*\b", searchable, re.IGNORECASE):
            electrical_pattern_score += 10.0
        if re.search(r"(?<![A-Z])\d+(?:\.\d+)?\s*(?:KW|KVA|A|V|HZ)\b", searchable, re.IGNORECASE):
            electrical_pattern_score += 6.0
        raw_score = positive_score + typed_score + electrical_pattern_score - architectural_score * 0.45
        return round(max(0.0, min(1.0, raw_score / 80.0)), 4)

    @staticmethod
    def _create_run_id() -> str:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        return f"run_{timestamp}"

    @staticmethod
    def _extract_region_text(entities: list[dict[str, Any]]) -> list[str]:
        texts: list[str] = []
        seen: set[str] = set()
        for entity in entities:
            value = str(entity.get("text") or "").strip()
            if value and value not in seen:
                seen.add(value)
                texts.append(value)
            attributes = entity.get("attributes")
            if isinstance(attributes, dict):
                for attribute_value in attributes.values():
                    value = str(attribute_value or "").strip()
                    if value and value not in seen:
                        seen.add(value)
                        texts.append(value)
        return texts

    @staticmethod
    def _update_run_summary(
        path: Path,
        *,
        project: str,
        run_id: str,
        drawing_name: str,
        layout_name: str | None,
        region_id: str,
        artifact_dir: Path,
        region_text: list[str],
        quote_relevance: float,
    ) -> None:
        document: dict[str, Any] = {
            "runId": run_id,
            "project": project,
            "drawingName": drawing_name,
            "layoutName": layout_name,
            "images": [],
        }
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    document["runId"] = loaded.get("runId", run_id)
                    document["project"] = loaded.get("project", project)
                    document["drawingName"] = loaded.get("drawingName", drawing_name)
                    document["layoutName"] = loaded.get("layoutName", layout_name)
                    if isinstance(loaded.get("images"), list):
                        document["images"] = loaded["images"]
            except (OSError, json.JSONDecodeError):
                pass
        images = [
            item
            for item in document["images"]
            if not isinstance(item, dict) or item.get("imageId") != region_id
        ]
        images.append({
            "imageId": region_id,
            "imageFile": str((artifact_dir / "region.png").relative_to(path.parent)),
            "text": region_text,
            "quoteRelevance": quote_relevance,
        })
        images.sort(key=lambda item: float(item.get("quoteRelevance", 0.0)) if isinstance(item, dict) else 0.0, reverse=True)
        for rank, item in enumerate(images, start=1):
            if isinstance(item, dict):
                item["rank"] = rank
        document["images"] = images
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")

    def _find_drawing(self, project: str, drawing_name: str) -> Path | None:
        project_dir = (self.root / project).resolve()
        try:
            project_dir.relative_to(self.root)
        except ValueError:
            return None
        if not project or not project_dir.is_dir():
            return None

        exact_matches = [
            path for path in project_dir.rglob(drawing_name)
            if path.is_file() and path.suffix.lower() in {".dxf", ".dwg"}
        ]
        if exact_matches:
            return exact_matches[0]

        dxf_candidates = sorted(project_dir.rglob("*.dxf"))
        if dxf_candidates:
            return dxf_candidates[0]
        dwg_candidates = sorted(project_dir.rglob("*.dwg"))
        return dwg_candidates[0] if dwg_candidates else None

    def _extract_dxf_region(
        self,
        drawing_path: Path,
        bounds: dict[str, dict[str, float]],
        layout_name: str | None,
    ) -> list[dict[str, Any]]:
        try:
            import ezdxf
            from ezdxf import bbox as ezdxf_bbox
        except ImportError as exc:
            raise CadRegionError("缺少 ezdxf，请执行 pip install -r requirements.txt") from exc

        cached_entries = self._get_dxf_entries(drawing_path, ezdxf, ezdxf_bbox)
        entities: list[dict[str, Any]] = []
        for entity_row in cached_entries:
            if layout_name and entity_row.get("layoutName") != layout_name:
                continue
            entity_box = entity_row["bounds"]
            if not self._intersects(bounds, entity_box):
                continue
            entities.append(entity_row)
            if len(entities) >= MAX_REGION_ENTITIES:
                break
        return entities

    def _get_dxf_entries(
        self,
        drawing_path: Path,
        ezdxf: Any,
        ezdxf_bbox: Any,
    ) -> list[dict[str, Any]]:
        resolved_path = drawing_path.resolve()
        stat = resolved_path.stat()
        signature = (stat.st_mtime_ns, stat.st_size)
        with self._dxf_cache_lock:
            if (
                self._dxf_cache_path == resolved_path
                and self._dxf_cache_signature == signature
                and self._dxf_cache_entries
            ):
                print(
                    f"[CAD_REGION] DXF cache hit: {resolved_path.name}, "
                    f"entries={len(self._dxf_cache_entries)}"
                )
                return self._dxf_cache_entries

            document = ezdxf.readfile(resolved_path)
            entries: list[dict[str, Any]] = []
            layouts = [("Model", document.modelspace())]
            layouts.extend(
                (layout.name, layout)
                for layout in document.layouts
                if layout.name.lower() != "model"
            )
            for layout_name, layout in layouts:
                for entity in layout:
                    self._append_dxf_entity_entries(
                        entity,
                        layout_name,
                        entries,
                        set(),
                    )

            self._dxf_cache_path = resolved_path
            self._dxf_cache_signature = signature
            self._dxf_cache_entries = entries
            print(
                f"[CAD_REGION] DXF cache loaded: {resolved_path.name}, "
                f"entries={len(entries)}"
            )
            return entries

    def _append_dxf_entity_entries(
        self,
        entity: Any,
        layout_name: str,
        entries: list[dict[str, Any]],
        block_stack: set[str],
        source_version: str | None = None,
    ) -> None:
        entity_type = entity.dxftype()
        layer_name = str(entity.dxf.get("layer", ""))
        if self._is_markup_layer(layer_name):
            return

        if entity_type == "INSERT":
            block_name = str(entity.dxf.get("name", ""))
            next_source = source_version
            if re.fullmatch(r"DWG[12]", block_name, re.IGNORECASE):
                next_source = block_name.upper()
            if block_name and block_name not in block_stack:
                try:
                    virtual_entities = entity.virtual_entities()
                except Exception:
                    virtual_entities = ()
                block_stack.add(block_name)
                for child in virtual_entities:
                    self._append_dxf_entity_entries(
                        child,
                        layout_name,
                        entries,
                        block_stack,
                        next_source,
                    )
                block_stack.remove(block_name)
                return

        try:
            entity_bounds = self._dxf_entity_bounds(entity)
        except Exception:
            return
        if entity_bounds is None:
            return
        row = self._serialize_dxf_entity(entity, entity_bounds)
        row["layoutName"] = layout_name
        if source_version:
            row["sourceVersion"] = source_version
        entries.append(row)

    @staticmethod
    def _is_markup_layer(layer_name: str) -> bool:
        return bool(re.search(r"markup|revision|修订|批注", layer_name, re.IGNORECASE))

    @staticmethod
    def _dxf_entity_bounds(entity: Any) -> dict[str, dict[str, float]] | None:
        from ezdxf import bbox as ezdxf_bbox

        entity_bounds = ezdxf_bbox.extents([entity], fast=True)
        if not entity_bounds.has_data:
            return None
        return {
            "min": {
                "x": float(entity_bounds.extmin.x),
                "y": float(entity_bounds.extmin.y),
            },
            "max": {
                "x": float(entity_bounds.extmax.x),
                "y": float(entity_bounds.extmax.y),
            },
        }

    def _serialize_dxf_entity(
        self,
        entity: Any,
        bounds: dict[str, dict[str, float]],
    ) -> dict[str, Any]:
        entity_type = entity.dxftype()
        row: dict[str, Any] = {
            "objectId": str(entity.dxf.get("handle", "")),
            "type": entity_type,
            "layer": str(entity.dxf.get("layer", "")),
            "bounds": bounds,
        }
        if entity_type == "TEXT":
            row["text"] = str(entity.dxf.get("text", ""))
            row["position"] = self._serialize_vector(entity.dxf.get("insert"))
        elif entity_type == "MTEXT":
            row["text"] = str(entity.plain_text())
            row["position"] = self._serialize_vector(entity.dxf.get("insert"))
        elif entity_type == "INSERT":
            row["blockName"] = str(entity.dxf.get("name", ""))
            row["position"] = self._serialize_vector(entity.dxf.get("insert"))
            row["rotation"] = float(entity.dxf.get("rotation", 0.0))
            attributes = {
                str(attribute.dxf.get("tag", "")): str(attribute.dxf.get("text", ""))
                for attribute in entity.attribs
                if str(attribute.dxf.get("tag", ""))
            }
            if attributes:
                row["attributes"] = attributes
        return row

    def _summarize_entities(self, entities: list[Any]) -> dict[str, Any]:
        type_counts: Counter[str] = Counter()
        layers: Counter[str] = Counter()
        texts: list[str] = []
        block_names: list[str] = []
        for raw_entity in entities:
            if not isinstance(raw_entity, dict):
                continue
            entity_type = str(raw_entity.get("type") or "UNKNOWN")
            layer = str(raw_entity.get("layer") or "")
            text = str(raw_entity.get("text") or "").strip()
            block_name = str(raw_entity.get("blockName") or "").strip()
            type_counts[entity_type] += 1
            if layer:
                layers[layer] += 1
            if text:
                texts.append(text)
            if block_name:
                block_names.append(block_name)
        return {
            "entityTypes": dict(type_counts.most_common()),
            "layers": dict(layers.most_common()),
            "texts": texts[:500],
            "blockNames": block_names[:500],
        }

    def _parse_bounds(self, raw_bounds: Any) -> dict[str, dict[str, float]]:
        if not isinstance(raw_bounds, dict):
            raise CadRegionError("bounds 格式无效")
        try:
            min_point = raw_bounds["min"]
            max_point = raw_bounds["max"]
            bounds = {
                "min": {"x": float(min_point["x"]), "y": float(min_point["y"])},
                "max": {"x": float(max_point["x"]), "y": float(max_point["y"])},
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise CadRegionError("bounds 必须包含 min/max 的 x、y 坐标") from exc
        if bounds["min"]["x"] >= bounds["max"]["x"] or bounds["min"]["y"] >= bounds["max"]["y"]:
            raise CadRegionError("bounds 范围必须大于零")
        return bounds

    def _decode_image(self, value: Any) -> bytes:
        if not isinstance(value, str) or not value.startswith("data:image/png;base64,"):
            raise CadRegionError("imageDataUrl 必须是 PNG Data URL")
        try:
            return base64.b64decode(value.split(",", 1)[1], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise CadRegionError("PNG Base64 数据无效") from exc

    @staticmethod
    def _intersects(
        left: dict[str, dict[str, float]],
        right: dict[str, dict[str, float]],
    ) -> bool:
        return not (
            left["max"]["x"] < right["min"]["x"]
            or left["min"]["x"] > right["max"]["x"]
            or left["max"]["y"] < right["min"]["y"]
            or left["min"]["y"] > right["max"]["y"]
        )

    @staticmethod
    def _serialize_vector(vector: Any) -> dict[str, float] | None:
        if vector is None:
            return None
        return {
            "x": float(vector.x),
            "y": float(vector.y),
            "z": float(getattr(vector, "z", 0.0)),
        }

    @staticmethod
    def _safe_name(value: str, fallback: str) -> str:
        cleaned = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", value).strip("_")
        return cleaned[:120] or fallback
