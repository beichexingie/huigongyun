from __future__ import annotations

import json
import math
import re
import unicodedata
import uuid
from collections import Counter, defaultdict
from dataclasses import fields, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from core.models import CabinetBom, BomItem, bom_item_to_bom_dict, bom_result_to_dict, cabinet_bom_to_bom_dict, cabinet_to_bom_dict
from pipeline.bom_generator import validate_bom
from services.llm_client import CompatibleChatClient, LlmError


class BomFusionError(ValueError):
    pass


CABINET_AUTO_THRESHOLD = 0.82
CABINET_REVIEW_THRESHOLD = 0.52
ITEM_AUTO_THRESHOLD = 0.86
ITEM_REVIEW_THRESHOLD = 0.58
MAX_LLM_PAIR_GROUPS = 24
CONSTRAINT_BATCH_ITEM_LIMIT = 80


CABINET_PROMPT = """
你是一个低压电气成套设备报价工作人员，你现在要完成电柜物料清单的融合工作。你负责判断不同来源的记录是否属于同一个电柜。Excel、CAD、PDF 都是独立 BOM 来源，不能因为来源不同就认为它们不同，也不能只因为名称相似就强行合并。

请综合判断：柜号、柜体名称、柜型、柜体规格、柜内物料集合、型号规格、图纸上下文。柜号与柜名是不同字段，例如“1D1”和“出线柜”可能属于同一个柜体，也可能不是。没有足够证据时返回 false，并说明需要确认。

只返回 JSON：
{"matches":[{"pair_id":"","same_cabinet":true,"confidence":0.0,"reason":""}]}

待判断候选：
{pairs}
""".strip()


ITEM_PROMPT = """
你是一个低压电气成套设备报价工作人员，你现在要完成电柜物料清单的融合工作。你负责融合同一个电柜中的 BOM 物料候选。Excel、CAD、PDF 的每一条记录都是证据来源。

要求：
1. 只有确认描述同一物料时才合并；不同型号、不同功能或不同回路的物料必须保留为不同项。
2. 不得编造原始资料中不存在的名称、型号、品牌或数量。
3. 数量默认不跨来源相加；相同来源的重复行可以合并。来源数量冲突时选择证据更充分的值，并写入 conflicts。
4. cabinet_no、cabinet_name、cabinet_type、cabinet_specification 是不同字段，不能相互替代。
5. 输出的物料字段只能是 item_id、cabinet_no、cabinet_name、cabinet_type、cabinet_specification、material_name、specification、unit、quantity、brand、evidence。

只返回 JSON：
{"items":[{"cluster_id":"","item_id":"","cabinet_no":"","cabinet_name":null,"cabinet_type":null,"cabinet_specification":null,"material_name":"","specification":null,"unit":"项","quantity":null,"brand":null,"evidence":""}],"conflicts":[],"decisions":[]}

项目约束：
{constraints}

同一柜体中的待判断物料：
{clusters}
""".strip()


CONSTRAINT_APPLICATION_PROMPT = """
你是一个低压电气成套设备报价工作人员，你现在要完成电柜物料清单的融合工作。你负责将项目约束应用到已经完成跨来源融合的柜体 BOM。输入中的 BOM 已经完成
Excel、CAD、PDF 之间的柜体匹配和物料融合；不要重新判断跨来源是否为同一柜体。

处理规则：
1. 必须逐条返回输入的全部 BOM 项，并原样保留 item_id；不能遗漏、合并或新增物料。
2. 仅当约束能明确适用于该物料时，才可调整型号规格、品牌、单位或数量；没有明确依据时保留原值。
3. 约束可用于补全已有字段、标出冲突或待确认，但不能凭空创建原 BOM 中没有的物料。
4. cabinet_no、cabinet_name、cabinet_type、cabinet_specification 是不同字段，不得相互替代。
5. 不涉及报价；输出中不得包含价格、金额、产品编码或报价相关字段。
6. evidence 只简要说明本次应用的约束；没有新增依据时可保留原 evidence。
7. 若约束不足或互相冲突，在 conflicts 中记录，不要静默猜测。

只返回严格 JSON：
{"items":[{"item_id":"","cabinet_no":"","cabinet_name":null,"cabinet_type":null,"cabinet_specification":null,"material_name":"","specification":null,"unit":"","quantity":null,"brand":null,"evidence":"","needs_confirmation":false}],"conflicts":[],"decisions":[]}

项目约束：
{constraints}

已融合 BOM（按完整柜体分批，通常不超过 80 项物料；单个超限柜体会单独成批）：
{bom_items}
""".strip()


class ConstrainedBomFusionService:
    """Fuse independent Excel, CAD and PDF BOMs with deterministic matching first."""

    BOM_FIELDS = {field.name for field in fields(BomItem)}

    def __init__(
        self,
        root: Path,
        text_client_factory: Callable[[], CompatibleChatClient | None],
    ) -> None:
        self.root = root.resolve()
        self.text_client_factory = text_client_factory
        self.output_root = self.root / ".huigongyun_data" / "project_runs"

    def fuse(
        self,
        project: str,
        excel_items: list[BomItem],
        pdf_items: list[BomItem],
        cad_items: list[BomItem],
        constraints: list[dict[str, Any]],
        progress: Callable[[str, str, int], None] | None = None,
        audit_dir: Path | None = None,
        excel_cabinets: list[CabinetBom] | None = None,
        pdf_cabinets: list[CabinetBom] | None = None,
        cad_cabinets: list[CabinetBom] | None = None,
    ) -> dict[str, Any]:
        source_items = {
            "excel": excel_items,
            "pdf": pdf_items,
            "cad": cad_items,
        }
        source_cabinets = {
            "excel": excel_cabinets or [],
            "pdf": pdf_cabinets or [],
            "cad": cad_cabinets or [],
        }
        candidates = self._tag_sources(source_items)
        if audit_dir is not None:
            audit_dir.mkdir(parents=True, exist_ok=True)
            self._write_json(audit_dir / "bom_fusion_input.json", {
                "excel": [bom_item_to_bom_dict(item) for item in excel_items],
                "pdf": [bom_item_to_bom_dict(item) for item in pdf_items],
                "cad": [bom_item_to_bom_dict(item) for item in cad_items],
                "constraints": constraints,
                "matching": {
                    "cabinetAutoThreshold": CABINET_AUTO_THRESHOLD,
                    "cabinetReviewThreshold": CABINET_REVIEW_THRESHOLD,
                    "itemAutoThreshold": ITEM_AUTO_THRESHOLD,
                    "itemReviewThreshold": ITEM_REVIEW_THRESHOLD,
                },
            })

        available_sources = [name for name, items in source_items.items() if items]
        if not candidates:
            cabinet_groups: list[dict[str, Any]] = []
            cabinet_resolution = {
                "strategy": "no_bom_sources",
                "profiles": [],
                "groups": [],
                "conflicts": [],
                "decisions": [],
                "autoMatchedCount": 0,
                "reviewCount": 0,
            }
        else:
            cabinet_groups = []
            cabinet_resolution = {}
        self._update(progress, "cabinet_matching", "正在标准化并匹配不同来源的柜体", 5)
        if candidates:
            profiles = self._cabinet_profiles(candidates)
            if len(available_sources) == 1:
                cabinet_groups = self._single_source_groups(profiles)
                cabinet_resolution = {
                    "strategy": "single_source_no_cross_source_matching",
                    "profiles": [self._profile_summary(profile) for profile in profiles],
                    "groups": cabinet_groups,
                    "conflicts": [],
                    "decisions": [],
                    "autoMatchedCount": 0,
                    "reviewCount": 0,
                }
            else:
                cabinet_groups, cabinet_resolution = self._resolve_cabinets(profiles)
        if audit_dir is not None:
            self._write_json(audit_dir / "cabinet_resolution.json", cabinet_resolution)

        fusion_client = self.text_client_factory()
        merged_items: list[BomItem] = []
        conflicts: list[dict[str, Any]] = list(cabinet_resolution.get("conflicts", []))
        decisions: list[dict[str, Any]] = list(cabinet_resolution.get("decisions", []))
        item_resolution: list[dict[str, Any]] = []
        fusion_traces: list[dict[str, Any]] = []
        total_groups = max(1, len(cabinet_groups))

        for group_index, cabinet_group in enumerate(cabinet_groups, 1):
            self._update(
                progress,
                "llm_fusion",
                f"正在融合第 {group_index}/{total_groups} 个柜体的多来源 BOM",
                10 + int(group_index / total_groups * 50),
            )
            clusters, resolution = self._resolve_items(cabinet_group)
            item_resolution.append({"group": cabinet_group["group_id"], **resolution})
            conflicts.extend(resolution.get("conflicts", []))
            decision_clusters = [cluster for cluster in clusters if cluster["needs_llm"]]
            deterministic_clusters = [cluster for cluster in clusters if not cluster["needs_llm"]]
            deterministic_items = self._clusters_to_items(deterministic_clusters, cabinet_group["canonical"])
            merged_items.extend(self._attach_cabinet_id(deterministic_items, cabinet_group["group_id"]))
            if not decision_clusters or fusion_client is None:
                fallback_items = self._clusters_to_items(decision_clusters, cabinet_group["canonical"])
                merged_items.extend(self._attach_cabinet_id(fallback_items, cabinet_group["group_id"]))
                if decision_clusters and fusion_client is None:
                    conflicts.append({
                        "type": "fusion_llm_unavailable",
                        "subject": cabinet_group["group_id"],
                        "decision": "keep_deterministic_merge",
                        "needs_confirmation": True,
                    })
                continue
            response, payload, prompt = self._request_items(fusion_client, [], cabinet_group, decision_clusters)
            model_items = self._items(payload.get("items"))
            normalized_items = self._normalize_llm_items(model_items, decision_clusters, cabinet_group["canonical"])
            merged_items.extend(self._attach_cabinet_id(normalized_items, cabinet_group["group_id"]))
            conflicts.extend(self._dict_list(payload.get("conflicts")))
            decisions.extend(self._dict_list(payload.get("decisions")))
            fusion_traces.append({
                "group": cabinet_group["group_id"],
                "rawResponse": response,
                "prompt": prompt,
            })

        merged_items = self._deduplicate_final_items(merged_items, conflicts)
        constraint_traces: list[dict[str, Any]] = []
        if constraints:
            merged_items, constraint_conflicts, constraint_decisions, constraint_traces = self._apply_constraints(
                merged_items,
                constraints,
                progress,
                audit_dir,
            )
            conflicts.extend(constraint_conflicts)
            decisions.extend(constraint_decisions)

        self._update(progress, "bom_validating", "正在校验融合 BOM 和约束应用结果", 92)
        issues = validate_bom(merged_items)
        cabinets = self._cabinet_summaries(cabinet_groups, source_cabinets)
        generated_at = datetime.now().isoformat(timespec="seconds")
        # A fusion invocation belongs to the caller's current run.  Never
        # write its artifacts to the project root, otherwise different runs
        # overwrite each other's BOM and trace files.
        output_dir = audit_dir.parent if audit_dir is not None else self.output_root / self._safe_name(project)
        output_dir.mkdir(parents=True, exist_ok=True)
        result = {
            "project": project,
            "generatedAt": generated_at,
            "strategy": "cross_source_fusion_then_bom_constraint_llm",
            "sourceCounts": {
                "excel": len(excel_items),
                "pdf": len(pdf_items),
                "cad": len(cad_items),
                "constraints": len(constraints),
                "availableSources": [name for name, items in source_items.items() if items],
                "missingSources": [name for name, items in source_items.items() if not items],
            },
            "bomCount": len(merged_items),
            **bom_result_to_dict(cabinets, merged_items),
            "conflicts": conflicts,
            "decisions": decisions,
            "issues": issues,
            "cabinetCount": len(cabinets),
            "llmGroupCount": len(fusion_traces),
            "constraintBatchCount": len(constraint_traces),
            "autoMatchedCabinetCount": cabinet_resolution.get("autoMatchedCount", 0),
            "reviewCabinetCount": cabinet_resolution.get("reviewCount", 0),
        }
        self._write_json(output_dir / "constrained_bom.json", result)
        self._write_json(output_dir / "cabinet_bom.json", [cabinet_to_bom_dict(cabinet) for cabinet in cabinets])
        self._write_json(output_dir / "bom_fusion_trace.json", fusion_traces)
        self._write_json(output_dir / "bom_constraint_trace.json", constraint_traces)
        self._write_json(output_dir / "bom_conflicts.json", conflicts)
        self._write_json(output_dir / "bom_fusion_decisions.json", decisions)
        if audit_dir is not None:
            self._write_json(audit_dir / "constrained_bom_before_postprocessing.json", result)
            self._write_json(audit_dir / "cabinet_bom.json", [cabinet_to_bom_dict(cabinet) for cabinet in cabinets])
            self._write_json(audit_dir / "bom_conflicts.json", conflicts)
            self._write_json(audit_dir / "bom_fusion_decisions.json", decisions)
            self._write_json(audit_dir / "bom_fusion_trace.json", fusion_traces)
            self._write_json(audit_dir / "bom_constraint_trace.json", constraint_traces)
            self._write_json(audit_dir / "item_resolution.json", item_resolution)
        self._update(progress, "bom_completed", f"融合 BOM 已生成，共 {len(merged_items)} 项", 100)
        return result

    def load(self, project: str) -> dict[str, Any]:
        project_dir = self.output_root / self._safe_name(project)
        candidates = [project_dir / "constrained_bom.json"]
        current_path = project_dir / "current_run.json"
        try:
            current = json.loads(current_path.read_text(encoding="utf-8")) if current_path.is_file() else {}
        except (OSError, json.JSONDecodeError):
            current = {}
        run_id = str(current.get("runId") or "") if isinstance(current, dict) else ""
        if run_id:
            candidates.append(project_dir / run_id / "constrained_bom.json")
        candidates.extend(sorted(project_dir.glob("run_*/constrained_bom.json"), key=lambda path: path.stat().st_mtime, reverse=True))
        for path in candidates:
            if not path.is_file():
                continue
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(value, dict):
                return value
        return {}

    @classmethod
    def deserialize_items(cls, rows: Any) -> list[BomItem]:
        return cls._items(rows)

    @classmethod
    def deserialize_bom_result(cls, result: Any) -> tuple[list[BomItem], list[CabinetBom]]:
        """Read canonical nested BOM results and fall back to legacy flat results."""
        if not isinstance(result, dict):
            return [], []
        cabinet_rows = result.get("cabinets")
        has_nested_items = isinstance(cabinet_rows, list) and any(
            isinstance(row, dict) and isinstance(row.get("items", row.get("bom")), list)
            for row in cabinet_rows
        )
        items, cabinets = cls.deserialize_source_cabinets(cabinet_rows)
        if has_nested_items:
            return items, cabinets
        cabinets = cls.deserialize_cabinets(result.get("cabinets"))
        items = cls.deserialize_items(result.get("items"))
        return items, cabinets

    @staticmethod
    def _nested_cabinets(cabinets: list[CabinetBom], items: list[BomItem], *, priced: bool = False) -> list[dict[str, Any]]:
        items_by_cabinet = defaultdict(list)
        for item in items:
            items_by_cabinet[item.cabinet_id or ""].append(item)
        return [
            cabinet_bom_to_bom_dict(cabinet, items_by_cabinet.get(cabinet.cabinet_id, []), priced=priced)
            for cabinet in cabinets
        ]

    @classmethod
    def deserialize_cabinets(cls, rows: Any) -> list[CabinetBom]:
        result: list[CabinetBom] = []
        if not isinstance(rows, list):
            return result
        for row in rows:
            if not isinstance(row, dict):
                continue
            result.append(CabinetBom(
                cabinet_id=str(row.get("cabinet_id") or uuid.uuid4().hex[:10]),
                cabinet_no=str(row.get("cabinet_no") or "待确认柜号"),
                cabinet_name=cls._optional_text(row.get("cabinet_name")),
                cabinet_type=cls._optional_text(row.get("cabinet_type")),
                cabinet_specification=cls._optional_text(row.get("cabinet_specification")),
                cabinet_quantity=cls._optional_float(row.get("cabinet_quantity")),
                quantity_source=cls._optional_text(row.get("quantity_source")),
                quantity_scope=str(row.get("quantity_scope") or "project_total"),
                quantity_evidence=row.get("quantity_evidence") if isinstance(row.get("quantity_evidence"), list) else [],
                quantity_conflict=bool(row.get("quantity_conflict", False)),
                unit=str(row.get("unit") or "台"),
                evidence=str(row.get("evidence") or ""),
                needs_confirmation=bool(row.get("needs_confirmation", True)),
            ))
        return result

    @classmethod
    def deserialize_source_cabinets(cls, rows: Any) -> tuple[list[BomItem], list[CabinetBom]]:
        """Read the canonical nested source BOM and restore item ownership."""
        if not isinstance(rows, list):
            return [], []
        cabinets: list[CabinetBom] = []
        items: list[BomItem] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            cabinet_rows = cls.deserialize_cabinets([row])
            if not cabinet_rows:
                continue
            cabinet = cabinet_rows[0]
            cabinets.append(cabinet)
            source_items = row.get("items")
            if not isinstance(source_items, list):
                source_items = row.get("bom")
            for item in cls._items(source_items):
                item.cabinet_id = cabinet.cabinet_id
                item.cabinet_no = cabinet.cabinet_no
                item.cabinet_name = cabinet.cabinet_name
                item.cabinet_type = cabinet.cabinet_type
                item.cabinet_specification = cabinet.cabinet_specification
                items.append(item)
        return items, cabinets

    @classmethod
    def split_cabinet_records(cls, items: list[BomItem]) -> tuple[list[BomItem], list[CabinetBom]]:
        """Separate legacy cabinet-as-an-item rows from component BOM rows."""
        components: list[BomItem] = []
        cabinets: list[CabinetBom] = []
        for item in items:
            material = cls._normalize_text(item.material_name)
            cabinet_type = cls._normalize_text(item.cabinet_type)
            is_cabinet = bool(material and cabinet_type and material == cabinet_type)
            if not is_cabinet:
                components.append(item)
                continue
            cabinet_id = f"source_{cls._normalize_identifier(item.cabinet_no) or uuid.uuid4().hex[:8]}"
            cabinets.append(CabinetBom(
                cabinet_id=cabinet_id,
                cabinet_no=item.cabinet_no,
                cabinet_name=item.cabinet_name,
                cabinet_type=item.cabinet_type,
                cabinet_specification=item.cabinet_specification,
                cabinet_quantity=item.quantity,
                unit=item.unit or "台",
                evidence=item.evidence,
                needs_confirmation=item.needs_confirmation or item.quantity is None,
            ))
        return components, cabinets

    @staticmethod
    def _tag_sources(source_items: dict[str, list[BomItem]]) -> list[dict[str, Any]]:
        records = []
        for source, items in source_items.items():
            for index, item in enumerate(items):
                records.append({"source": source, "index": index, "item": bom_item_to_bom_dict(item)})
        return records

    def _cabinet_profiles(self, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for candidate in candidates:
            item = candidate["item"]
            source = candidate["source"]
            no = self._normalize_identifier(item.get("cabinet_no"))
            name = self._normalize_text(item.get("cabinet_name"))
            key = no or name or "__unknown__"
            grouped[(source, key)].append(candidate)
        profiles = []
        for index, ((source, key), records) in enumerate(grouped.items(), 1):
            first = records[0]["item"]
            profiles.append({
                "profile_id": f"{source}_cabinet_{index:04d}",
                "source": source,
                "source_key": key,
                "records": records,
                "cabinet_no": first.get("cabinet_no"),
                "cabinet_name": first.get("cabinet_name"),
                "cabinet_type": first.get("cabinet_type"),
                "cabinet_specification": first.get("cabinet_specification"),
                "material_text": " ".join(self._item_text(record["item"]) for record in records),
            })
        return profiles

    def _single_source_groups(self, profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Keep one source's cabinet BOMs independent before constraint application."""
        return [
            {
                "group_id": f"cabinet_group_{index:04d}",
                "members": [profile],
                "memberIds": [profile["profile_id"]],
                "canonical": self._canonical_cabinet([profile]),
            }
            for index, profile in enumerate(profiles, 1)
        ]

    @staticmethod
    def _attach_cabinet_id(items: list[BomItem], cabinet_id: str) -> list[BomItem]:
        return [replace(item, cabinet_id=cabinet_id) for item in items]

    def _cabinet_summaries(
        self,
        groups: list[dict[str, Any]],
        source_cabinets: dict[str, list[CabinetBom]],
    ) -> list[CabinetBom]:
        summaries: list[CabinetBom] = []
        for group in groups:
            canonical = group["canonical"]
            matched: list[CabinetBom] = []
            for member in group["members"]:
                member_no = self._normalize_identifier(member.get("cabinet_no"))
                member_name = self._normalize_text(member.get("cabinet_name"))
                for cabinet in source_cabinets.get(member["source"], []):
                    cabinet_no = self._normalize_identifier(cabinet.cabinet_no)
                    cabinet_name = self._normalize_text(cabinet.cabinet_name)
                    if (member_no and cabinet_no == member_no) or (member_name and cabinet_name == member_name):
                        matched.append(cabinet)
            source_priority = {"cad": 0, "pdf": 1, "excel": 2}
            quantity_records = [
                {
                    "source": member["source"],
                    "quantity": cabinet.cabinet_quantity,
                    "scope": "per_cabinet" if member["source"] == "excel" else "project_total",
                    "evidence": cabinet.evidence,
                }
                for member in group["members"]
                for cabinet in source_cabinets.get(member["source"], [])
                if ((self._normalize_identifier(member.get("cabinet_no")) and self._normalize_identifier(cabinet.cabinet_no) == self._normalize_identifier(member.get("cabinet_no")))
                    or (self._normalize_text(member.get("cabinet_name")) and self._normalize_text(cabinet.cabinet_name) == self._normalize_text(member.get("cabinet_name"))))
                and cabinet.cabinet_quantity is not None
            ]
            quantity_records.sort(key=lambda record: source_priority.get(record["source"], 99))
            selected = quantity_records[0] if quantity_records else {
                "source": None,
                "quantity": 1.0,
                "scope": "project_total",
                "evidence": "",
            }
            normalized_quantities = {float(record["quantity"]) for record in quantity_records}
            quantity = selected["quantity"]
            quantity_conflict = len(normalized_quantities) > 1
            needs_confirmation = not quantity_records or quantity_conflict or selected["source"] == "excel"
            evidence = "; ".join(dict.fromkeys(
                cabinet.evidence for cabinet in matched if cabinet.evidence
            ))
            if quantity_conflict:
                evidence = f"柜体数量来源冲突，按 CAD > PDF > Excel 选择 {selected['source']}={quantity}；{evidence}".strip("；")
            elif selected["source"] == "excel":
                evidence = f"Excel 仅提供单柜 BOM，项目总数量暂按 1 台待确认；{evidence}".strip("；")
            summaries.append(CabinetBom(
                cabinet_id=group["group_id"],
                cabinet_no=str(canonical.get("cabinet_no") or "待确认柜号"),
                cabinet_name=canonical.get("cabinet_name"),
                cabinet_type=canonical.get("cabinet_type"),
                cabinet_specification=canonical.get("cabinet_specification"),
                cabinet_quantity=quantity,
                quantity_source=selected["source"],
                quantity_scope=selected["scope"],
                quantity_evidence=quantity_records,
                quantity_conflict=quantity_conflict,
                unit="台",
                evidence=evidence or "未找到明确柜体数量，暂按 1 台并标记待确认",
                needs_confirmation=needs_confirmation,
            ))
        return summaries

    def _apply_constraints(
        self,
        items: list[BomItem],
        constraints: list[dict[str, Any]],
        progress: Callable[[str, str, int], None] | None,
        audit_dir: Path | None,
    ) -> tuple[list[BomItem], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Apply text constraints only after cross-source BOM fusion has completed."""
        batches = self._constraint_batches(items)
        if not batches:
            return items, [], [], []

        client = self._constraint_client()
        updated_items: list[BomItem] = []
        conflicts: list[dict[str, Any]] = []
        decisions: list[dict[str, Any]] = []
        traces: list[dict[str, Any]] = []
        total_batches = len(batches)
        self._write_constraint_progress(
            audit_dir,
            total_batches=total_batches,
            completed_batches=0,
            items=[],
            conflicts=conflicts,
            decisions=decisions,
            traces=traces,
            status="running",
        )
        for batch_index, batch in enumerate(batches, 1):
            originals = [item for group in batch for item in group["items"]]
            subject = [group["cabinet"]["cabinet_no"] for group in batch]
            self._update(
                progress,
                "llm_fusion",
                f"正在应用第 {batch_index}/{total_batches} 批柜体 BOM 约束（{len(batch)} 个柜体，{len(originals)} 项物料）",
                62 + int(batch_index / total_batches * 25),
            )
            if client is None:
                updated_items.extend(originals)
                conflicts.append({
                    "type": "constraint_llm_unavailable",
                    "subject": subject,
                    "decision": "keep_fused_bom",
                    "needs_confirmation": True,
                })
            else:
                try:
                    response, payload, prompt = self._request_constraints(client, constraints, batch)
                except LlmError as exc:
                    updated_items.extend(originals)
                    conflicts.append({
                        "type": "constraint_llm_failed",
                        "subject": subject,
                        "error": str(exc),
                        "decision": "keep_fused_bom",
                        "needs_confirmation": True,
                    })
                    traces.append({
                        "batch": batch_index,
                        "cabinetCount": len(batch),
                        "itemCount": len(originals),
                        "cabinetNos": subject,
                        "status": "fallback_after_llm_failure",
                        "error": str(exc),
                    })
                else:
                    returned = self._dict_list(payload.get("items"))
                    if not returned:
                        updated_items.extend(originals)
                        conflicts.append({
                            "type": "constraint_llm_empty_result",
                            "subject": subject,
                            "decision": "keep_fused_bom",
                            "needs_confirmation": True,
                        })
                    else:
                        original_ids = {item.item_id for item in originals}
                        returned_ids = {
                            str(row.get("item_id") or "").strip()
                            for row in returned
                            if str(row.get("item_id") or "").strip()
                        }
                        missing_ids = sorted(original_ids - returned_ids)
                        unexpected_ids = sorted(returned_ids - original_ids)
                        if missing_ids:
                            conflicts.append({
                                "type": "constraint_llm_incomplete_result",
                                "subject": subject,
                                "missingItemIds": missing_ids,
                                "decision": "keep_original_items",
                                "needs_confirmation": True,
                            })
                        if unexpected_ids:
                            conflicts.append({
                                "type": "constraint_llm_unexpected_items",
                                "subject": subject,
                                "unexpectedItemIds": unexpected_ids,
                                "decision": "ignore_unrecognized_items",
                                "needs_confirmation": True,
                            })
                        updated_items.extend(self._apply_constraint_rows(originals, returned))
                    conflicts.extend(self._dict_list(payload.get("conflicts")))
                    decisions.extend(self._dict_list(payload.get("decisions")))
                    traces.append({
                        "batch": batch_index,
                        "cabinetCount": len(batch),
                        "itemCount": len(originals),
                        "cabinetNos": subject,
                        "status": "completed",
                        "rawResponse": response,
                        "prompt": prompt,
                    })
            if client is None:
                traces.append({
                    "batch": batch_index,
                    "cabinetCount": len(batch),
                    "itemCount": len(originals),
                    "cabinetNos": subject,
                    "status": "fallback_without_llm",
                })
            self._write_constraint_progress(
                audit_dir,
                total_batches=total_batches,
                completed_batches=batch_index,
                items=updated_items,
                conflicts=conflicts,
                decisions=decisions,
                traces=traces,
                status="running" if batch_index < total_batches else "completed",
            )
        return updated_items, conflicts, decisions, traces

    def _write_constraint_progress(
        self,
        audit_dir: Path | None,
        *,
        total_batches: int,
        completed_batches: int,
        items: list[BomItem],
        conflicts: list[dict[str, Any]],
        decisions: list[dict[str, Any]],
        traces: list[dict[str, Any]],
        status: str,
    ) -> None:
        if audit_dir is None:
            return
        self._write_json(audit_dir / "bom_constraint_progress.json", {
            "status": status,
            "totalBatches": total_batches,
            "completedBatches": completed_batches,
            "itemCount": len(items),
            "items": [bom_item_to_bom_dict(item) for item in items],
            "conflicts": conflicts,
            "decisions": decisions,
            "updatedAt": datetime.now().isoformat(timespec="seconds"),
        })
        self._write_json(audit_dir / "bom_constraint_trace.json", traces)

    def _constraint_batches(self, items: list[BomItem]) -> list[list[dict[str, Any]]]:
        grouped: dict[tuple[str, str, str, str], list[BomItem]] = defaultdict(list)
        for item in items:
            key = (
                self._normalize_identifier(item.cabinet_no) or "unknown",
                self._normalize_text(item.cabinet_name),
                self._normalize_text(item.cabinet_type),
                self._normalize_text(item.cabinet_specification),
            )
            grouped[key].append(item)
        cabinets = []
        for cabinet_items in grouped.values():
            first = cabinet_items[0]
            cabinets.append({
                "cabinet": {
                    "cabinet_no": first.cabinet_no,
                    "cabinet_name": first.cabinet_name,
                    "cabinet_type": first.cabinet_type,
                    "cabinet_specification": first.cabinet_specification,
                },
                "items": cabinet_items,
            })
        batches: list[list[dict[str, Any]]] = []
        current_batch: list[dict[str, Any]] = []
        current_count = 0
        for cabinet in cabinets:
            cabinet_count = len(cabinet["items"])
            if current_batch and current_count + cabinet_count > CONSTRAINT_BATCH_ITEM_LIMIT:
                batches.append(current_batch)
                current_batch = []
                current_count = 0
            current_batch.append(cabinet)
            current_count += cabinet_count
        if current_batch:
            batches.append(current_batch)
        return batches

    def _constraint_client(self) -> CompatibleChatClient | Any | None:
        configured = self.text_client_factory()
        if not isinstance(configured, CompatibleChatClient):
            return configured
        return CompatibleChatClient(
            api_url=configured.api_url,
            api_key=configured.api_key,
            model=configured.model,
            timeout=configured.timeout,
            use_system_proxy=configured.use_system_proxy,
            max_tokens=configured.max_tokens,
            reasoning_effort="",
            thinking="",
            json_mode=configured.json_mode,
        )

    def _request_constraints(
        self,
        client: CompatibleChatClient,
        constraints: list[dict[str, Any]],
        batch: list[dict[str, Any]],
    ) -> tuple[str, dict[str, Any], str]:
        bom_units = [
            {
                "cabinet": group["cabinet"],
                "items": [bom_item_to_bom_dict(item) for item in group["items"]],
            }
            for group in batch
        ]
        prompt = CONSTRAINT_APPLICATION_PROMPT.replace(
            "{constraints}", json.dumps(constraints, ensure_ascii=False)
        ).replace("{bom_items}", json.dumps(bom_units, ensure_ascii=False))
        response, payload = client.chat_json([{"role": "user", "content": prompt}])
        return response, payload, prompt

    def _apply_constraint_rows(self, originals: list[BomItem], returned: list[dict[str, Any]]) -> list[BomItem]:
        returned_by_id = {
            str(row.get("item_id") or "").strip(): row
            for row in returned
            if str(row.get("item_id") or "").strip()
        }
        result = []
        for original in originals:
            row = returned_by_id.get(original.item_id)
            if row is None:
                result.append(original)
                continue
            quantity = self._optional_float(row.get("quantity")) if "quantity" in row else original.quantity
            result.append(replace(
                original,
                cabinet_no=original.cabinet_no,
                cabinet_name=self._optional_text(row.get("cabinet_name")) or original.cabinet_name,
                cabinet_type=self._optional_text(row.get("cabinet_type")) or original.cabinet_type,
                cabinet_specification=self._optional_text(row.get("cabinet_specification")) or original.cabinet_specification,
                material_name=original.material_name,
                specification=self._optional_text(row.get("specification")) or original.specification,
                unit=str(row.get("unit") or "").strip() or original.unit,
                quantity=quantity,
                brand=self._optional_text(row.get("brand")) or original.brand,
                evidence=str(row.get("evidence") or "").strip() or original.evidence,
                needs_confirmation=bool(row["needs_confirmation"]) if "needs_confirmation" in row else original.needs_confirmation,
                selection_source="constraint_llm",
            ))
        return result

    def _resolve_cabinets(self, profiles: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        parent = list(range(len(profiles)))
        ambiguous_pairs = []
        scores = []
        for left_index, left in enumerate(profiles):
            for right_index in range(left_index):
                right = profiles[right_index]
                if left["source"] == right["source"]:
                    continue
                score, evidence = self._cabinet_similarity(left, right)
                if score >= CABINET_AUTO_THRESHOLD or self._exact_identifier(left, right):
                    self._union(parent, left_index, right_index)
                    scores.append({"left": left["profile_id"], "right": right["profile_id"], "score": score, "action": "auto_merge", "evidence": evidence})
                elif score >= CABINET_REVIEW_THRESHOLD:
                    ambiguous_pairs.append({
                        "pair_id": f"cabinet_pair_{len(ambiguous_pairs) + 1:04d}",
                        "left": left,
                        "right": right,
                        "score": score,
                        "evidence": evidence,
                    })
                    scores.append({"left": left["profile_id"], "right": right["profile_id"], "score": score, "action": "llm_review", "evidence": evidence})

        llm_decisions = []
        client = self.text_client_factory() if ambiguous_pairs else None
        if client is not None:
            for offset in range(0, len(ambiguous_pairs), MAX_LLM_PAIR_GROUPS):
                subset = ambiguous_pairs[offset:offset + MAX_LLM_PAIR_GROUPS]
                response, payload, _ = self._request_cabinets(client, subset)
                for match in self._dict_list(payload.get("matches")):
                    pair = next((candidate for candidate in subset if candidate["pair_id"] == str(match.get("pair_id"))), None)
                    same = bool(match.get("same_cabinet"))
                    if pair and same and float(match.get("confidence") or 0) >= CABINET_REVIEW_THRESHOLD:
                        left_index = profiles.index(pair["left"])
                        right_index = profiles.index(pair["right"])
                        self._union(parent, left_index, right_index)
                    llm_decisions.append({**match, "response_group": offset // MAX_LLM_PAIR_GROUPS + 1})

        groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for index, profile in enumerate(profiles):
            groups[self._find(parent, index)].append(profile)
        resolved = []
        conflicts = []
        for group_index, members in enumerate(groups.values(), 1):
            canonical = self._canonical_cabinet(members)
            resolved.append({
                "group_id": f"cabinet_group_{group_index:04d}",
                "members": members,
                "memberIds": [member["profile_id"] for member in members],
                "canonical": canonical,
            })
        for pair in ambiguous_pairs:
            left_index = profiles.index(pair["left"])
            right_index = profiles.index(pair["right"])
            if self._find(parent, left_index) != self._find(parent, right_index):
                conflicts.append({
                    "type": "cabinet_identity_ambiguous",
                    "subject": f"{pair['left']['profile_id']} / {pair['right']['profile_id']}",
                    "score": pair["score"],
                    "evidence": pair["evidence"],
                    "decision": "keep_separate",
                    "needs_confirmation": True,
                })
        return resolved, {
            "profiles": [self._profile_summary(profile) for profile in profiles],
            "groups": resolved,
            "scores": scores,
            "llmDecisions": llm_decisions,
            "conflicts": conflicts,
            "decisions": llm_decisions,
            "autoMatchedCount": sum(1 for score in scores if score["action"] == "auto_merge"),
            "reviewCount": len(ambiguous_pairs),
        }

    def _resolve_items(self, cabinet_group: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        records = [record for profile in cabinet_group["members"] for record in profile["records"]]
        parent = list(range(len(records)))
        ambiguous = []
        pair_scores = []
        for left_index, left in enumerate(records):
            for right_index in range(left_index):
                right = records[right_index]
                if left["source"] == right["source"] and self._item_key_dict(left["item"]) == self._item_key_dict(right["item"]):
                    self._union(parent, left_index, right_index)
                    pair_scores.append({"left": left_index, "right": right_index, "score": 1.0, "action": "same_source_merge", "evidence": {}})
        for left_index, left in enumerate(records):
            for right_index in range(left_index):
                right = records[right_index]
                if left["source"] == right["source"]:
                    continue
                score, evidence = self._item_similarity(left["item"], right["item"])
                if score >= ITEM_AUTO_THRESHOLD:
                    self._union(parent, left_index, right_index)
                    pair_scores.append({"left": left_index, "right": right_index, "score": score, "action": "auto_merge", "evidence": evidence})
                elif score >= ITEM_REVIEW_THRESHOLD:
                    self._union(parent, left_index, right_index)
                    ambiguous.append((left_index, right_index, score, evidence))
                    pair_scores.append({"left": left_index, "right": right_index, "score": score, "action": "llm_review", "evidence": evidence})
        clusters: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for index, record in enumerate(records):
            clusters[self._find(parent, index)].append(record)
        cluster_rows = []
        for cluster_index, cluster_records in enumerate(clusters.values(), 1):
            sources = {record["source"] for record in cluster_records}
            member_indexes = {records.index(item) for item in cluster_records}
            related_ambiguous = any(
                left in member_indexes and right in member_indexes
                for left, right, _, _ in ambiguous
            )
            has_conflicting_fields = self._has_field_conflict(cluster_records)
            cluster_rows.append({
                "cluster_id": f"item_cluster_{cluster_index:04d}",
                "records": cluster_records,
                "needs_llm": len(sources) > 1 and (related_ambiguous or has_conflicting_fields),
                "source_count": len(sources),
            })
        conflicts = []
        for left, right, score, evidence in ambiguous:
            if self._find(parent, left) != self._find(parent, right):
                conflicts.append({
                    "type": "material_identity_ambiguous",
                    "subject": f"{records[left]['item'].get('material_name')} / {records[right]['item'].get('material_name')}",
                    "score": score,
                    "evidence": evidence,
                    "decision": "keep_separate_until_llm",
                    "needs_confirmation": True,
                })
        return cluster_rows, {"clusters": self._cluster_summary(cluster_rows), "pairScores": pair_scores, "conflicts": conflicts, "decisions": []}

    def _request_cabinets(self, client: CompatibleChatClient, pairs: list[dict[str, Any]]) -> tuple[str, dict[str, Any], str]:
        compact = []
        for pair in pairs:
            compact.append({
                "pair_id": pair["pair_id"],
                "left": self._profile_for_prompt(pair["left"]),
                "right": self._profile_for_prompt(pair["right"]),
                "similarity": pair["score"],
                "evidence": pair["evidence"],
            })
        prompt = CABINET_PROMPT.replace("{pairs}", json.dumps(compact, ensure_ascii=False))
        response, payload = client.chat_json([{"role": "user", "content": prompt}])
        return response, payload, prompt

    def _request_items(self, client: CompatibleChatClient, constraints: list[dict[str, Any]], cabinet_group: dict[str, Any], clusters: list[dict[str, Any]]) -> tuple[str, dict[str, Any], str]:
        payload = [{
            "cluster_id": cluster["cluster_id"],
            "records": cluster["records"],
        } for cluster in clusters]
        prompt = ITEM_PROMPT.replace("{constraints}", json.dumps(constraints, ensure_ascii=False)).replace(
            "{clusters}", json.dumps({"cabinet": cabinet_group["canonical"], "clusters": payload}, ensure_ascii=False)
        )
        response, result = client.chat_json([{"role": "user", "content": prompt}])
        return response, result, prompt

    def _clusters_to_items(self, clusters: list[dict[str, Any]], canonical: dict[str, Any]) -> list[BomItem]:
        result = []
        for cluster in clusters:
            records = cluster["records"]
            if not records:
                continue
            result.append(self._merge_records(records, canonical, sum_same_source=True))
        return result

    def _normalize_llm_items(self, items: list[BomItem], clusters: list[dict[str, Any]], canonical: dict[str, Any]) -> list[BomItem]:
        expected_ids = {cluster["cluster_id"] for cluster in clusters}
        clusters_by_id = {cluster["cluster_id"]: cluster for cluster in clusters}
        returned_ids = {item.item_id for item in items if item.item_id in expected_ids}
        if not returned_ids:
            return self._clusters_to_items(clusters, canonical)
        result = []
        for item in items:
            if not item.material_name:
                continue
            item.cabinet_no = canonical.get("cabinet_no") or item.cabinet_no
            item.cabinet_name = item.cabinet_name or canonical.get("cabinet_name")
            item.cabinet_type = item.cabinet_type or canonical.get("cabinet_type")
            item.cabinet_specification = item.cabinet_specification or canonical.get("cabinet_specification")
            item.item_id = item.item_id or uuid.uuid4().hex[:10]
            source_cluster = clusters_by_id.get(item.item_id)
            if source_cluster:
                source_scope = self._merged_procurement_scope(
                    [record["item"] for record in source_cluster.get("records", [])]
                )
                if source_scope != "new_purchase":
                    item.procurement_scope = source_scope
            result.append(item)
        missing_clusters = [cluster for cluster in clusters if cluster["cluster_id"] not in returned_ids]
        result.extend(self._clusters_to_items(missing_clusters, canonical))
        return result

    def _merge_records(self, records: list[dict[str, Any]], canonical: dict[str, Any], sum_same_source: bool) -> BomItem:
        values = [record["item"] for record in records]
        grouped_quantity: dict[str, list[float]] = defaultdict(list)
        for record, value in zip(records, values):
            quantity = self._optional_float(value.get("quantity"))
            if quantity is not None:
                grouped_quantity[str(record.get("source") or "unknown")].append(quantity)
        quantities = [sum(rows) if sum_same_source else rows[-1] for rows in grouped_quantity.values() if rows]
        quantity = quantities[0] if quantities and all(abs(item - quantities[0]) < 1e-9 for item in quantities) else (quantities[0] if quantities else None)
        material = self._most_common(values, "material_name")
        return BomItem(
            item_id=str(self._most_common(values, "item_id") or uuid.uuid4().hex[:10]),
            cabinet_no=str(canonical.get("cabinet_no") or self._most_common(values, "cabinet_no") or "待确认柜号"),
            material_name=str(material or "待确认物料"),
            cabinet_name=canonical.get("cabinet_name") or self._most_common(values, "cabinet_name"),
            cabinet_type=canonical.get("cabinet_type") or self._most_common(values, "cabinet_type"),
            cabinet_specification=canonical.get("cabinet_specification") or self._most_common(values, "cabinet_specification"),
            specification=self._most_common(values, "specification"),
            unit=str(self._most_common(values, "unit") or "项"),
            quantity=quantity,
            brand=self._most_common(values, "brand"),
            evidence=self._evidence(values),
            confidence=1.0 if len({self._normalize_text(value.get("material_name")) for value in values}) == 1 else 0.75,
            needs_confirmation=not self._fields_consistent(values, ("specification", "brand", "quantity")),
            selection_source="model" if len(values) > 1 else str(values[0].get("source") or "model"),
            procurement_scope=self._merged_procurement_scope(values),
        )

    def _deduplicate_final_items(self, items: list[BomItem], conflicts: list[dict[str, Any]]) -> list[BomItem]:
        result: list[BomItem] = []
        for item in items:
            duplicate = next((existing for existing in result if self._normalize_identifier(existing.cabinet_no) == self._normalize_identifier(item.cabinet_no) and self._item_key(existing) == self._item_key(item)), None)
            if duplicate is None:
                result.append(item)
            elif duplicate.quantity == item.quantity and duplicate.specification == item.specification:
                duplicate.evidence = "; ".join(filter(None, [duplicate.evidence, item.evidence]))
            else:
                conflicts.append({"type": "final_duplicate_conflict", "subject": item.material_name, "decision": "keep_separate", "needs_confirmation": True})
                result.append(item)
        return result

    def _cabinet_similarity(self, left: dict[str, Any], right: dict[str, Any]) -> tuple[float, dict[str, Any]]:
        features = []
        no_score = self._identifier_similarity(left.get("cabinet_no"), right.get("cabinet_no"))
        if no_score is not None:
            features.append((no_score, 0.30))
        for key, weight in (("cabinet_name", 0.15), ("cabinet_type", 0.15), ("cabinet_specification", 0.15)):
            score = self._cosine_text(left.get(key), right.get(key))
            if score is not None:
                features.append((score, weight))
        item_score = self._cosine_text(left.get("material_text"), right.get("material_text"))
        if item_score is not None:
            features.append((item_score, 0.25))
        total_weight = sum(weight for _, weight in features)
        score = sum(value * weight for value, weight in features) / total_weight if total_weight else 0.0
        return score, {"cabinetNo": no_score, "cabinetName": self._cosine_text(left.get("cabinet_name"), right.get("cabinet_name")), "cabinetType": self._cosine_text(left.get("cabinet_type"), right.get("cabinet_type")), "cabinetSpecification": self._cosine_text(left.get("cabinet_specification"), right.get("cabinet_specification")), "materials": item_score}

    def _item_similarity(self, left: dict[str, Any], right: dict[str, Any]) -> tuple[float, dict[str, Any]]:
        name = self._cosine_text(left.get("material_name"), right.get("material_name")) or 0.0
        spec = self._cosine_text(left.get("specification"), right.get("specification")) or 0.0
        brand = self._cosine_text(left.get("brand"), right.get("brand")) or 0.0
        unit = 1.0 if self._normalize_text(left.get("unit")) == self._normalize_text(right.get("unit")) else 0.0
        score = name * 0.40 + spec * 0.40 + brand * 0.10 + unit * 0.10
        return score, {"materialName": name, "specification": spec, "brand": brand, "unit": unit}

    @staticmethod
    def _exact_identifier(left: dict[str, Any], right: dict[str, Any]) -> bool:
        left_no = ConstrainedBomFusionService._normalize_identifier(left.get("cabinet_no"))
        right_no = ConstrainedBomFusionService._normalize_identifier(right.get("cabinet_no"))
        return bool(left_no and right_no and left_no == right_no)

    @staticmethod
    def _canonical_cabinet(members: list[dict[str, Any]]) -> dict[str, Any]:
        values = {}
        for key in ("cabinet_no", "cabinet_name", "cabinet_type", "cabinet_specification"):
            options = [member.get(key) for member in members if str(member.get(key) or "").strip()]
            values[key] = options[0] if options else None
        values["aliases"] = [{"source": member["source"], "cabinet_no": member.get("cabinet_no"), "cabinet_name": member.get("cabinet_name")} for member in members]
        return values

    @staticmethod
    def _profile_summary(profile: dict[str, Any]) -> dict[str, Any]:
        return {key: profile.get(key) for key in ("profile_id", "source", "cabinet_no", "cabinet_name", "cabinet_type", "cabinet_specification", "material_text")}

    def _profile_for_prompt(self, profile: dict[str, Any]) -> dict[str, Any]:
        return {**self._profile_summary(profile), "items": [record["item"] for record in profile["records"]]}

    @staticmethod
    def _cluster_summary(clusters: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"cluster_id": cluster["cluster_id"], "sources": sorted({record["source"] for record in cluster["records"]}), "records": cluster["records"], "needs_llm": cluster["needs_llm"]} for cluster in clusters]

    @staticmethod
    def _find(parent: list[int], value: int) -> int:
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    @classmethod
    def _union(cls, parent: list[int], left: int, right: int) -> None:
        left_root = cls._find(parent, left)
        right_root = cls._find(parent, right)
        if left_root != right_root:
            parent[right_root] = left_root

    @classmethod
    def _has_field_conflict(cls, records: list[dict[str, Any]]) -> bool:
        return not cls._fields_consistent([record["item"] for record in records], ("specification", "brand", "quantity"))

    @classmethod
    def _fields_consistent(cls, values: list[dict[str, Any]], keys: tuple[str, ...]) -> bool:
        for key in keys:
            normalized = {cls._normalize_text(value.get(key)) for value in values if str(value.get(key) or "").strip()}
            if len(normalized) > 1:
                return False
        return True

    @classmethod
    def _item_key(cls, item: BomItem) -> str:
        return "|".join(cls._normalize_text(value) for value in (item.material_name, item.specification, item.unit))

    @classmethod
    def _item_key_dict(cls, item: dict[str, Any]) -> str:
        return "|".join(cls._normalize_text(item.get(key)) for key in ("material_name", "specification", "unit"))

    @classmethod
    def _source_cabinet_count(cls, items: list[BomItem]) -> int:
        keys = {
            cls._normalize_identifier(item.cabinet_no) or cls._normalize_text(item.cabinet_name) or "unknown"
            for item in items
        }
        return len(keys)

    @staticmethod
    def _item_text(item: dict[str, Any]) -> str:
        return " ".join(str(item.get(key) or "") for key in ("material_name", "specification", "brand"))

    @classmethod
    def _most_common(cls, values: list[dict[str, Any]], key: str) -> Any:
        options = [value.get(key) for value in values if str(value.get(key) or "").strip()]
        if not options:
            return None
        normalized = Counter(cls._normalize_text(option) for option in options)
        target = normalized.most_common(1)[0][0]
        return next(option for option in options if cls._normalize_text(option) == target)

    @classmethod
    def _evidence(cls, values: list[dict[str, Any]]) -> str:
        sources = sorted({str(value.get("source") or "") for value in values if value.get("source")})
        evidence = [str(value.get("evidence") or "").strip() for value in values if str(value.get("evidence") or "").strip()]
        parts = (["来源：" + ",".join(sources)] if sources else []) + evidence
        return "; ".join(dict.fromkeys(parts))

    @staticmethod
    def _normalize_text(value: Any) -> str:
        text = unicodedata.normalize("NFKC", str(value or "")).lower().strip()
        return re.sub(r"[\s\-_/\\,，。:：()（）\[\]【】]+", "", text)

    @classmethod
    def _normalize_identifier(cls, value: Any) -> str:
        text = cls._normalize_text(value)
        return "" if text in {"", "待确认柜号", "未知", "null", "none"} else text

    @classmethod
    def _cosine_text(cls, left: Any, right: Any) -> float | None:
        left_vector = cls._char_vector(left)
        right_vector = cls._char_vector(right)
        if not left_vector or not right_vector:
            return None
        numerator = sum(left_vector[key] * right_vector.get(key, 0.0) for key in left_vector)
        denominator = math.sqrt(sum(value * value for value in left_vector.values())) * math.sqrt(sum(value * value for value in right_vector.values()))
        return numerator / denominator if denominator else 0.0

    @classmethod
    def _identifier_similarity(cls, left: Any, right: Any) -> float | None:
        left_value = cls._normalize_identifier(left)
        right_value = cls._normalize_identifier(right)
        if not left_value or not right_value:
            return None
        if left_value == right_value:
            return 1.0
        return cls._cosine_text(left_value, right_value)

    @classmethod
    def _char_vector(cls, value: Any) -> dict[str, float]:
        text = cls._normalize_text(value)
        if not text:
            return {}
        grams = []
        if len(text) == 1:
            grams.append(text)
        else:
            grams.extend(text[index:index + 2] for index in range(len(text) - 1))
            grams.extend(text[index:index + 3] for index in range(len(text) - 2))
        counts = Counter(grams)
        return {key: 1.0 + math.log(value) for key, value in counts.items()}

    @classmethod
    def _items(cls, rows: Any) -> list[BomItem]:
        result: list[BomItem] = []
        if not isinstance(rows, list):
            return result
        for row in rows:
            if not isinstance(row, dict):
                continue
            material_name = str(row.get("material_name") or "").strip()
            if not material_name:
                continue
            result.append(BomItem(
                item_id=str(row.get("item_id") or row.get("cluster_id") or uuid.uuid4().hex[:10]),
                cabinet_no=str(row.get("cabinet_no") or "待确认柜号"),
                material_name=material_name,
                cabinet_id=cls._optional_text(row.get("cabinet_id")),
                cabinet_name=cls._optional_text(row.get("cabinet_name")),
                cabinet_type=cls._optional_text(row.get("cabinet_type")),
                cabinet_specification=cls._optional_text(row.get("cabinet_specification")),
                specification=cls._optional_text(row.get("specification")),
                unit=str(row.get("unit") or "项"),
                quantity=cls._optional_float(row.get("quantity")),
                quantity_scope=str(row.get("quantity_scope") or "per_cabinet"),
                procurement_scope=str(row.get("procurement_scope") or "new_purchase"),
                brand=cls._optional_text(row.get("brand")),
                evidence=str(row.get("evidence") or ""),
                confidence=max(0.0, min(cls._optional_float(row.get("confidence")) or 0.0, 1.0)),
                needs_confirmation=bool(row.get("needs_confirmation", True)),
                selection_source=str(row.get("selection_source") or "model"),
            ))
        return result

    @staticmethod
    def _merged_procurement_scope(values: list[dict[str, Any]]) -> str:
        scopes = {str(value.get("procurement_scope") or "new_purchase").strip().lower() for value in values}
        for scope in ("removal", "reuse", "replacement", "addition"):
            if scope in scopes:
                return scope
        evidence = " ".join(
            str(value.get(field) or "")
            for value in values
            for field in ("evidence", "material_name", "specification")
        )
        if any(marker in evidence for marker in ("利旧", "保留", "不在本次范围")):
            return "reuse"
        if any(marker in evidence for marker in ("拆除", "取消")):
            return "removal"
        if any(marker in evidence for marker in ("更换", "替换", "改造")):
            return "replacement"
        if "新增" in evidence:
            return "addition"
        return "new_purchase"

    @staticmethod
    def _optional_text(value: Any) -> str | None:
        text = str(value or "").strip()
        return text or None

    @staticmethod
    def _optional_float(value: Any) -> float | None:
        if value in {None, ""}:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _dict_list(value: Any) -> list[dict[str, Any]]:
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    @staticmethod
    def _update(progress, stage: str, message: str, percent: int) -> None:
        if progress:
            progress(stage, message, percent)

    @staticmethod
    def _safe_name(value: str) -> str:
        return "".join(character if character not in '<>:"/\\|?*' else "_" for character in value).strip(" .")

    @staticmethod
    def _write_json(path: Path, value: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
