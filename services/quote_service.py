from __future__ import annotations

import json
from typing import Any

from core.knowledge_base import KnowledgeBase
from core.models import BomItem
from services.llm_client import CompatibleChatClient, LlmError, extract_json


PRICE_ESTIMATION_PROMPT = """
你是低压成套设备报价助理。请只为缺少可靠公开表价的 BOM 项给出“预算估算单价”。

规则：
1. 不得声称访问了网站、供应商或实时价格；这不是实时报价。
2. 估价只用于学生工程预算，必须保守并标记为估算，置信度不得超过 0.45。
3. 输入资料中明确的型号、品牌和规格优先；不得用泛化经验覆盖它们。
4. 无法给出合理估计时，unit_price 填 null，不得编造。
5. 不估算数量为空的“按长度/按回路核算”辅材。
6. 金额单位为人民币元，单价必须为非负数字。
7. 只输出合法 JSON，不要输出 Markdown：
{"estimates":[{"item_id":"","unit_price":null,"confidence":0.0,"reason":""}]}

项目输入附件（优先级最高）：
{project_input}

待估价 BOM：
{items}
""".strip()


def _as_price(value: Any) -> float | None:
    if not isinstance(value, (int, float)):
        return None
    price = float(value)
    if price < 0 or price > 10_000_000:
        return None
    return price


def _estimate_missing_prices(
    items: list[BomItem],
    client: CompatibleChatClient | None,
    offline: bool,
    project_input: str,
) -> tuple[dict[str, dict[str, Any]], list[str], dict[str, str]]:
    candidates = [item for item in items if item.unit_price is None and isinstance(item.quantity, (int, float))]
    if not candidates:
        return {}, [], {}
    if offline or not client:
        return {}, ["文本模型未配置，缺价项保留待人工确认。"], {}
    payload = [
        {
            "item_id": item.item_id,
            "material_name": item.material_name,
            "specification": item.specification,
            "brand": item.brand,
            "unit": item.unit,
            "quantity": item.quantity,
            "selection_source": item.selection_source,
        }
        for item in candidates
    ]
    prompt = PRICE_ESTIMATION_PROMPT.replace("{project_input}", project_input[:30_000]).replace(
        "{items}", json.dumps(payload, ensure_ascii=False)
    )
    trace = {"quote_prompt": prompt}
    try:
        response = client.chat([{"role": "user", "content": prompt}])
        trace["quote_response"] = response
        data = extract_json(response)
    except LlmError as exc:
        return {}, [f"价格估算模型调用失败: {exc}"], trace
    estimates: dict[str, dict[str, Any]] = {}
    allowed_ids = {item.item_id for item in candidates}
    for row in data.get("estimates", []):
        if not isinstance(row, dict) or row.get("item_id") not in allowed_ids:
            continue
        price = _as_price(row.get("unit_price"))
        if price is None:
            continue
        estimates[str(row["item_id"])] = {
            "price": price,
            "price_type": "model_estimate",
            "price_source": "model_knowledge_estimate",
            "price_confidence": min(max(float(row.get("confidence", 0.25) or 0.25), 0.0), 0.45),
            "observed_at": None,
            "reason": str(row.get("reason") or "模型基于规格的预算估算，非实时公开报价"),
        }
    return estimates, [], trace


def build_quote(
    items: list[BomItem],
    knowledge_base: KnowledgeBase,
    client: CompatibleChatClient | None,
    offline: bool,
    project_input: str,
) -> tuple[dict[str, Any], list[str], dict[str, str]]:
    """Apply price priority and return a transparent project quote summary.

    Manual/local public observations are never overwritten.  Model values are a
    last-resort budget estimate and do not pretend to be a supplier quotation.
    """
    direct_prices = 0
    for item in items:
        known = knowledge_base.price_for_item(item)
        if not known:
            continue
        item.unit_price = known["price"]
        item.price_type = known["price_type"]
        item.price_source = known["price_source"]
        item.price_confidence = known["price_confidence"]
        item.price_observed_at = known["observed_at"]
        item.amount = item.unit_price * item.quantity if isinstance(item.quantity, (int, float)) else None
        if item.price_type != "manual_override":
            item.needs_confirmation = True
        direct_prices += 1

    estimates, errors, trace = _estimate_missing_prices(items, client, offline, project_input)
    estimated_prices = 0
    for item in items:
        estimate = estimates.get(item.item_id)
        if not estimate:
            continue
        item.unit_price = estimate["price"]
        item.price_type = estimate["price_type"]
        item.price_source = estimate["price_source"]
        item.price_confidence = estimate["price_confidence"]
        item.price_observed_at = None
        item.amount = item.unit_price * item.quantity if isinstance(item.quantity, (int, float)) else None
        item.evidence = f"{item.evidence}; {estimate['reason']}"
        item.needs_confirmation = True
        estimated_prices += 1

    lines = []
    subtotal = 0.0
    pending_count = 0
    estimated_count = 0
    for item in items:
        if item.amount is not None:
            subtotal += item.amount
        else:
            pending_count += 1
        if item.price_type == "model_estimate":
            estimated_count += 1
        lines.append({
            "item_id": item.item_id,
            "cabinet_no": item.cabinet_no,
            "material_name": item.material_name,
            "specification": item.specification,
            "brand": item.brand,
            "unit": item.unit,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "amount": item.amount,
            "price_type": item.price_type or "pending_confirmation",
            "price_source": item.price_source,
            "price_confidence": item.price_confidence,
            "price_observed_at": item.price_observed_at,
            "needs_confirmation": item.needs_confirmation,
        })
    defaults = knowledge_base.quote_defaults
    extras = defaults.get("extra_costs", {}) if isinstance(defaults, dict) else {}
    return {
        "currency": "CNY",
        "price_mode": (defaults.get("price_mode", {}) if isinstance(defaults, dict) else {}).get("default", "pending_confirmation"),
        "subtotal_known_or_estimated": round(subtotal, 2),
        "total": None if pending_count else round(subtotal, 2),
        "pending_line_count": pending_count,
        "estimated_line_count": estimated_count,
        "direct_price_line_count": direct_prices,
        "extra_costs": extras,
        "lines": lines,
        "notice": "本报价仅使用可追溯表价、人工覆盖或模型预算估算；成本价、折扣、运费和人工费未获得项目依据时不自动编造。",
    }, errors, trace
