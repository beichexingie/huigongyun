from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any


class WebResearchCandidateStore:
    """Keep online research as reviewable candidates, never runtime defaults.

    Serper responses are useful evidence, but they are not a verified product
    catalogue or price table.  This store is deliberately separate from
    ``product_catalog.json`` and ``price_observations.json`` so a later human
    review is required before any record can affect a BOM or quotation.
    """

    FILE_NAME = "web_research_candidates.json"

    def __init__(self, root: Path, max_records: int = 3000) -> None:
        packaged = root / "knowledge_base"
        runtime = root / ".huigongyun_data" / "knowledge_base"
        self.directory = packaged if (packaged / "product_catalog.json").is_file() else runtime
        self.path = self.directory / self.FILE_NAME
        self.max_records = max(100, min(int(max_records), 20_000))

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    @staticmethod
    def _id(prefix: str, *parts: object) -> str:
        raw = "\n".join(str(part or "").strip() for part in parts).encode("utf-8")
        return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:20]}"

    def _load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {
                "schema_version": "1.0",
                "description": "Serper/模型在线研究候选；仅供人工审核后导入正式知识库，不参与运行时匹配或报价。",
                "records": [],
            }
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {
                "schema_version": "1.0",
                "description": "Serper/模型在线研究候选；仅供人工审核后导入正式知识库，不参与运行时匹配或报价。",
                "records": [],
            }
        if not isinstance(data, dict):
            return {"schema_version": "1.0", "records": []}
        data.setdefault("schema_version", "1.0")
        data.setdefault("records", [])
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    @staticmethod
    def _append_unique(values: list[Any], value: Any, limit: int = 20) -> None:
        if value in (None, "") or value in values:
            return
        values.append(value)
        if len(values) > limit:
            del values[:-limit]

    def _upsert(
        self,
        records: list[dict[str, Any]],
        incoming: dict[str, Any],
        project: str,
        run_id: str,
        now: str,
    ) -> bool:
        candidate_id = str(incoming["candidate_id"])
        existing = next((record for record in records if record.get("candidate_id") == candidate_id), None)
        if existing is None:
            incoming.update({
                "status": "pending_review",
                "first_seen_at": now,
                "last_seen_at": now,
                "seen_count": 1,
                "project_refs": [project],
                "run_refs": [run_id],
            })
            records.append(incoming)
            return True
        # Retain any human review fields/status, refreshing only the observed
        # web evidence and audit references.
        for key, value in incoming.items():
            if value not in (None, "", [], {}):
                existing[key] = value
        existing["last_seen_at"] = now
        existing["seen_count"] = int(existing.get("seen_count") or 0) + 1
        projects = existing.setdefault("project_refs", [])
        runs = existing.setdefault("run_refs", [])
        if isinstance(projects, list):
            self._append_unique(projects, project)
        if isinstance(runs, list):
            self._append_unique(runs, run_id)
        return False

    def archive(self, project: str, run_id: str, trace: dict[str, Any]) -> dict[str, Any]:
        """Archive compact Serper evidence and source-validated model candidates."""
        data = self._load()
        records = [row for row in data.get("records", []) if isinstance(row, dict)]
        now = self._now()
        added = 0
        refreshed = 0
        raw_count = 0
        reviewed_count = 0

        for search in trace.get("searches", []):
            if not isinstance(search, dict):
                continue
            result = search.get("result") or {}
            if not isinstance(result, dict):
                continue
            query = str(search.get("query") or result.get("query") or "").strip()
            item_id = str(search.get("item_id") or "").strip()
            for result_type in ("organic", "shopping"):
                for row in result.get(result_type) or []:
                    if not isinstance(row, dict):
                        continue
                    source_url = str(row.get("link") or "").strip()
                    title = str(row.get("title") or "").strip()
                    if not source_url or not title:
                        continue
                    candidate = {
                        "candidate_id": self._id("search", result_type, source_url, title),
                        "candidate_type": "search_evidence",
                        "source_kind": "serper_search",
                        "result_type": result_type,
                        "item_id": item_id or None,
                        "query": query or None,
                        "title": title,
                        "source_url": source_url,
                        "snippet": str(row.get("snippet") or "").strip() or None,
                        "listed_price_text": str(row.get("price") or "").strip() or None,
                        "merchant": str(row.get("source") or "").strip() or None,
                        "observed_at": str(result.get("fetched_at") or now),
                    }
                    if self._upsert(records, candidate, project, run_id, now):
                        added += 1
                    else:
                        refreshed += 1
                    raw_count += 1

        for row in trace.get("reviewed_candidates", []):
            if not isinstance(row, dict):
                continue
            source_url = str(row.get("source_url") or "").strip()
            material_name = str(row.get("material_name") or "").strip()
            brand = str(row.get("brand") or "").strip() or None
            model = str(row.get("model") or "").strip() or None
            price = row.get("unit_price")
            if not source_url or not material_name or (not brand and not model and not isinstance(price, (int, float))):
                continue
            candidate = {
                "candidate_id": self._id("research", material_name, brand, model, price, source_url),
                "candidate_type": "component_candidate",
                "source_kind": "serper_reviewed_candidate",
                "item_id": str(row.get("item_id") or "") or None,
                "material_name": material_name,
                "input_specification": str(row.get("input_specification") or "").strip() or None,
                "unit": str(row.get("unit") or "").strip() or None,
                "brand": brand,
                "model": model,
                "unit_price": float(price) if isinstance(price, (int, float)) else None,
                "currency": str(row.get("currency") or "CNY"),
                "price_type": "web_observation" if isinstance(price, (int, float)) else None,
                "source_url": source_url,
                "evidence": str(row.get("evidence") or row.get("recommendation") or "").strip() or None,
                "confidence": min(max(float(row.get("confidence", 0) or 0), 0.0), 0.65),
                "observed_at": str(row.get("fetched_at") or now),
                "queries": row.get("queries") if isinstance(row.get("queries"), list) else [],
            }
            if self._upsert(records, candidate, project, run_id, now):
                added += 1
            else:
                refreshed += 1
            reviewed_count += 1

        # A candidate archive is an evidence log.  Drop only the oldest
        # unreviewed records when the configured cap is exceeded; anything a
        # human has reviewed or promoted is retained.
        if len(records) > self.max_records:
            pinned = [row for row in records if row.get("status") != "pending_review"]
            pending = [row for row in records if row.get("status") == "pending_review"]
            pending.sort(key=lambda row: str(row.get("last_seen_at") or ""), reverse=True)
            records = pinned + pending[:max(0, self.max_records - len(pinned))]
        data["records"] = records
        data["updated_at"] = now
        self._save(data)
        return {
            "enabled": True,
            "path": str(self.path),
            "raw_search_results_seen": raw_count,
            "reviewed_candidates_seen": reviewed_count,
            "records_added": added,
            "records_refreshed": refreshed,
            "total_records": len(records),
            "note": "所有网络记录均为待审核候选，未写入正式产品目录或可运行价格库。",
        }
