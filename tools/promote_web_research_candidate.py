"""Review and selectively promote archived web-research candidates.

Examples:
    python -m tools.promote_web_research_candidate --list
    python -m tools.promote_web_research_candidate --candidate-id research.xxxx --as both
    python -m tools.promote_web_research_candidate --candidate-id research.xxxx --as price --enable-price

Promotion is intentionally explicit: archived Serper results never influence
runtime matching or pricing until this command is run after human review.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from core.web_research_candidates import WebResearchCandidateStore


def _norm(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", ".", str(value or "").lower()).strip(".")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _target_directory(root: Path) -> Path:
    packaged = root / "knowledge_base"
    return packaged if (packaged / "product_catalog.json").is_file() else root / ".huigongyun_data" / "knowledge_base"


def _list(records: list[dict[str, Any]]) -> None:
    for row in records:
        if row.get("candidate_type") != "component_candidate":
            continue
        print("\t".join([
            str(row.get("candidate_id") or ""),
            str(row.get("status") or "pending_review"),
            str(row.get("material_name") or ""),
            str(row.get("brand") or ""),
            str(row.get("model") or ""),
            str(row.get("unit_price") if row.get("unit_price") is not None else ""),
            str(row.get("source_url") or ""),
        ]))


def main() -> None:
    parser = argparse.ArgumentParser(description="审核后将 Serper 候选转入正式本地知识库")
    parser.add_argument("--list", action="store_true", help="列出可审核的元器件候选")
    parser.add_argument("--candidate-id", help="web_research_candidates.json 中的候选 ID")
    parser.add_argument("--as", dest="target", choices=("product", "price", "both"), help="导入为产品目录、价格观察或两者")
    parser.add_argument("--category", default="unclassified", help="产品目录分类，默认 unclassified")
    parser.add_argument("--enable-price", action="store_true", help="确认公开价格可用于运行时报价（默认仍待确认）")
    args = parser.parse_args()
    if not args.list and (not args.candidate_id or not args.target):
        parser.error("请使用 --list，或同时提供 --candidate-id 和 --as")
    if args.candidate_id and not args.target:
        parser.error("指定 --candidate-id 时还必须指定 --as")

    root = Path(__file__).resolve().parents[1]
    store = WebResearchCandidateStore(root)
    if not store.path.is_file():
        raise FileNotFoundError(f"尚无网络候选库: {store.path}")
    archive = _load(store.path)
    records = [row for row in archive.get("records", []) if isinstance(row, dict)]
    if args.list:
        print("候选ID\t状态\t物料\t品牌\t型号\t公开单价\t来源")
        _list(records)
        if not args.candidate_id:
            return

    candidate = next((row for row in records if row.get("candidate_id") == args.candidate_id), None)
    if not candidate or candidate.get("candidate_type") != "component_candidate":
        raise ValueError("未找到可提升的元器件候选；搜索证据记录不能直接导入")
    if args.target in {"product", "both"} and not str(candidate.get("model") or "").strip():
        raise ValueError("该候选没有可靠型号，不能导入正式产品目录")
    if args.target in {"price", "both"} and not isinstance(candidate.get("unit_price"), (int, float)):
        raise ValueError("该候选没有明确公开单价，不能导入价格观察库")
    target_dir = _target_directory(root)
    changed: list[str] = []
    timestamp = datetime.now().isoformat(timespec="seconds")

    if args.target in {"product", "both"}:
        model = str(candidate.get("model") or "").strip()
        product_path = target_dir / "product_catalog.json"
        products = _load(product_path)
        product_id = f"web.{_norm(candidate.get('brand'))}.{_norm(model)}".strip(".")[:180]
        record = {
            "product_id": product_id,
            "category": args.category,
            "canonical_name": candidate.get("material_name"),
            "aliases": [model],
            "brand": candidate.get("brand"),
            "model": model,
            "spec_pattern": candidate.get("input_specification"),
            "unit": candidate.get("unit") or "项",
            "selection_rule": "网络候选经人工审核后导入；仍应以项目输入和图纸为准。",
            "evidence": [f"人工审核的网络候选 {candidate.get('candidate_id')}", candidate.get("source_url")],
            "confidence": candidate.get("confidence") or 0.5,
        }
        rows = products.setdefault("records", [])
        rows[:] = [row for row in rows if row.get("product_id") != product_id]
        rows.append(record)
        _save(product_path, products)
        changed.append(f"产品目录 {product_id}")

    if args.target in {"price", "both"}:
        price = candidate.get("unit_price")
        price_path = target_dir / "price_observations.json"
        prices = _load(price_path)
        price_id = f"web.{candidate.get('candidate_id')}"[:180]
        record = {
            "price_id": price_id,
            "product_id": f"web.{_norm(candidate.get('brand'))}.{_norm(candidate.get('model'))}"[:180] if candidate.get("model") else None,
            "brand": candidate.get("brand"),
            "model": candidate.get("model"),
            "price": float(price),
            "currency": candidate.get("currency") or "CNY",
            "price_type": "web_observation",
            "tax_included": None,
            "observed_at": candidate.get("observed_at"),
            "source_url": candidate.get("source_url"),
            "source_kind": "serper_reviewed_candidate",
            "runtime_eligible": bool(args.enable_price),
            "notes": f"人工审核的网络候选 {candidate.get('candidate_id')}；{candidate.get('evidence') or ''}",
        }
        rows = prices.setdefault("records", [])
        rows[:] = [row for row in rows if row.get("price_id") != price_id]
        rows.append(record)
        _save(price_path, prices)
        changed.append(f"价格观察 {price_id}（运行时采用={bool(args.enable_price)}）")

    candidate["status"] = "promoted"
    candidate["promoted_at"] = timestamp
    candidate["promoted_targets"] = changed
    _save(store.path, archive)
    print("已提升：" + "；".join(changed))


if __name__ == "__main__":
    main()
