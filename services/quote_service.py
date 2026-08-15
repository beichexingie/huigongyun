from __future__ import annotations

import json
from typing import Any

from core.knowledge_base import KnowledgeBase
from core.models import CabinetBom, BomItem, cabinet_display_name, cabinet_identity_key
from services.llm_client import CompatibleChatClient, LlmError


PRICE_ESTIMATION_PROMPT = """
你是低压成套设备报价助理。请只为缺少可靠公开表价的 BOM 项给出“预算估算单价”。

规则：
1. 不得声称访问了网站、供应商或实时价格；这不是实时报价。
2. 估价只用于学生工程预算，必须保守并标记为估算，置信度不得超过 0.45。
3. 输入资料中明确的型号、品牌和规格优先；不得用泛化经验覆盖它们。
4. 必须为输入中的每一项给出一个非负预算单价；这是项目初步报价的默认值，不是实时询价或供应商承诺。
5. 即便规格不完整或数量为暂定值，也要按材料类别、单位和工程常识给出保守的初始预算价，并在 reason 中说明估价前提。
6. 金额单位为人民币元，单价必须为非负数字。
7. 只输出合法 JSON，不要输出 Markdown：
{"estimates":[{"item_id":"","unit_price":0.0,"confidence":0.0,"reason":""}]}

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


def _effective_quantity(item: BomItem, cabinet_quantities: dict[str, float]) -> float | None:
    if not isinstance(item.quantity, (int, float)):
        return None
    if item.quantity_scope == "project_total":
        return float(item.quantity)
    cabinet_quantity = cabinet_quantities.get(item.cabinet_id or "", 1.0)
    return float(item.quantity) * cabinet_quantity


def _extra_cost_values(defaults: dict[str, Any] | None) -> dict[str, float]:
    """Normalize quote-default extra-cost records to editable numeric values.

    The knowledge file stores metadata such as ``enabled_by_default`` and
    ``amount``.  The report/UI must receive only numbers, otherwise the
    browser renders the metadata object as ``[object Object]``.
    """
    source = defaults if isinstance(defaults, dict) else {}
    result: dict[str, float] = {}
    for name in ("labor", "freight", "packaging", "commissioning"):
        raw = source.get(name, 0)
        if isinstance(raw, dict):
            raw = raw.get("amount", 0)
        try:
            value = float(raw or 0)
        except (TypeError, ValueError):
            value = 0.0
        result[name] = max(value, 0.0)
    return result


# This is deliberately a small, transparent last-resort table rather than an
# attempt to masquerade as a supplier price database.  It means a student
# project can still export a complete *budget* quote when Serper, the local
# price table, or the text model cannot return a usable price.  A human quote
# always takes precedence and the resulting rows remain marked for review.
_BUDGET_DEFAULTS: tuple[tuple[tuple[str, ...], float, str], ...] = (
    (("blokset", "blokset", "prisma", "mcc柜", "mcc柜体"), 12000.0, "成套柜体暂估"),
    (("电容柜", "补偿柜", "有源滤波柜", "svg柜"), 18000.0, "电能质量柜体暂估"),
    (("柜体", "配电柜", "配电箱", "机柜"), 4500.0, "柜体/结构件暂估"),
    (("框架断路器", "acb"), 18000.0, "框架断路器暂估"),
    (("双电源", "ats", "wts", "atmt"), 6500.0, "双电源切换装置暂估"),
    (("塑壳断路器", "mccb", "nsx"), 1200.0, "塑壳断路器暂估"),
    (("微型断路器", "微断", "mcb", "ic65"), 120.0, "微型断路器暂估"),
    (("浪涌", "防雷", "spd", "iprf"), 850.0, "浪涌保护器暂估"),
    (("电流互感器", "ct"), 180.0, "电流互感器暂估"),
    (("电表", "多功能表", "仪表", "pm"), 950.0, "仪表暂估"),
    (("变频器", "vfd", "atv630", "atv930"), 8000.0, "变频器暂估"),
    (("软起动器", "soft starter", "ats480"), 5000.0, "软起动器暂估"),
    (("电容器", "电抗器", "svg", "有源滤波", "apf"), 3500.0, "电能质量元件暂估"),
    (("接触器", "继电器", "控制器", "按钮", "指示灯"), 180.0, "控制元件暂估"),
    (("端子", "端板", "标记", "线号"), 80.0, "端子及标识暂估"),
    (("母排", "铜排", "零线排", "地线排", "接地排"), 600.0, "母排/接地排暂估"),
    (("导线", "电缆", "线槽", "扎带", "固定件", "绝缘"), 150.0, "布线辅材暂估"),
    (("风机", "温湿度", "加热器"), 260.0, "柜内环境附件暂估"),
)


def _fallback_budget_price(item: BomItem) -> tuple[float, str]:
    """Return a deterministic initial price when no price source is available."""
    text = f"{item.material_name} {item.specification or ''}".casefold()
    for keywords, price, reason in _BUDGET_DEFAULTS:
        if any(keyword.casefold() in text for keyword in keywords):
            return price, reason
    # Unit-sensitive generic values keep common low-value accessories from
    # inheriting an implausibly high item price.
    if item.unit == "米":
        return 25.0, "按米计通用材料暂估"
    if item.unit in {"个", "只"}:
        return 100.0, "通用元器件暂估"
    if item.unit == "套":
        return 300.0, "通用成套辅材暂估"
    return 500.0, "未分类材料暂估"


def _complete_budget_fields(items: list[BomItem]) -> int:
    """Fill safe, visibly provisional fields needed for a complete budget sheet.

    The original unknown values are retained in evidence; these placeholders
    never claim to be an input/drawing fact and are always reviewable.
    """
    completed = 0
    for item in items:
        changes: list[str] = []
        if not item.specification:
            item.specification = "通用成套辅材，规格按图纸和规范核定"
            changes.append("规格型号采用通用预算默认")
        if not item.brand or any(token in str(item.brand) for token in (
            "国产通用件", "成套柜厂家", "柜体厂家自制", "预算默认厂商",
            "默认厂商", "预算厂商", "通用厂商",
        )):
            item.brand = "施耐德电气"
            changes.append("品牌采用施耐德电气预算选型")
        if not isinstance(item.quantity, (int, float)) or float(item.quantity) < 0:
            item.quantity = 1.0
            changes.append("数量暂按1项")
        if changes:
            item.needs_confirmation = True
            item.evidence = f"{item.evidence}; 预算兜底：{'，'.join(changes)}".strip("; ")
            completed += 1
    return completed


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
        return {}, ["文本模型未配置，缺价项将采用本地预算默认值。"], {}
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
        response, data = client.chat_json([{"role": "user", "content": prompt}])
        trace["quote_response"] = response
    except (LlmError, ValueError, TypeError) as exc:
        return {}, [f"价格估算模型调用失败，将采用本地预算默认值: {exc}"], trace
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
    cabinet_quantities: dict[str, float] | None = None,
) -> tuple[dict[str, Any], list[str], dict[str, str]]:
    """Apply price priority and return a transparent project quote summary.

    Manual/local public observations are never overwritten.  Model values are a
    last-resort budget estimate and do not pretend to be a supplier quotation.
    """
    cabinet_quantities = cabinet_quantities or {}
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
        quantity = _effective_quantity(item, cabinet_quantities)
        item.amount = item.unit_price * quantity if quantity is not None else None
        if item.price_type != "manual_override":
            item.needs_confirmation = True
        direct_prices += 1

    # This happens after input/local/web matching so it cannot suppress a
    # later higher-priority selection source, but before the price model so
    # every line sent to it has quoteable fields.
    provisional_field_count = _complete_budget_fields(items)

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
        quantity = _effective_quantity(item, cabinet_quantities)
        item.amount = item.unit_price * quantity if quantity is not None else None
        item.evidence = f"{item.evidence}; {estimate['reason']}"
        item.needs_confirmation = True
        estimated_prices += 1

    # The model is helpful but not a single point of failure.  Never emit a
    # blank price/amount line in the budget worksheet merely because it was
    # unavailable, truncated its JSON, or skipped a low-value accessory.
    default_prices = 0
    for item in items:
        if item.unit_price is not None:
            continue
        price, reason = _fallback_budget_price(item)
        item.unit_price = price
        item.price_type = "budget_default"
        item.price_source = "local_budget_default_table"
        item.price_confidence = 0.15
        item.price_observed_at = None
        quantity = _effective_quantity(item, cabinet_quantities)
        item.amount = round(price * quantity, 2) if quantity is not None else None
        item.evidence = f"{item.evidence}; 预算兜底单价：{reason}".strip("; ")
        item.needs_confirmation = True
        default_prices += 1

    lines = []
    subtotal = 0.0
    pending_count = 0
    estimated_count = 0
    for item in items:
        if item.amount is not None:
            subtotal += item.amount
        else:
            pending_count += 1
        if item.price_type in {"model_estimate", "budget_default"}:
            estimated_count += 1
        lines.append({
            "item_id": item.item_id,
            "cabinet_no": item.cabinet_no,
            "cabinet_name": item.cabinet_name,
            "cabinet_type": item.cabinet_type,
            "cabinet_specification": item.cabinet_specification,
            "material_name": item.material_name,
            "specification": item.specification,
            "brand": item.brand,
            "unit": item.unit,
            "quantity": item.quantity,
            "quantity_scope": item.quantity_scope,
            "cabinet_quantity": cabinet_quantities.get(item.cabinet_id or "", 1.0),
            "total_quantity": _effective_quantity(item, cabinet_quantities),
            "evidence": item.evidence,
            "unit_price": item.unit_price,
            "amount": item.amount,
            "price_type": item.price_type or "pending_confirmation",
            "price_source": item.price_source,
            "price_confidence": item.price_confidence,
            "price_observed_at": item.price_observed_at,
            "needs_confirmation": item.needs_confirmation,
        })
    defaults = knowledge_base.quote_defaults
    extra_defaults = defaults.get("extra_costs", {}) if isinstance(defaults, dict) else {}
    extras = _extra_cost_values(extra_defaults)
    return {
        "currency": "CNY",
        "price_mode": "budget_estimate",
        "subtotal_known_or_estimated": round(subtotal, 2),
        "total": None if pending_count else round(subtotal, 2),
        "pending_line_count": pending_count,
        "estimated_line_count": estimated_count,
        "budget_default_line_count": default_prices,
        "provisional_field_line_count": provisional_field_count,
        "direct_price_line_count": direct_prices,
        "extra_costs": extras,
        "lines": lines,
        "notice": "这是完整的初步预算报价：优先采用输入、公开表价和人工覆盖；其余由模型或本地预算默认值补齐。所有“预算暂定/预算默认”行均可直接人工修改，不能作为供应商正式报价或成本价。",
    }, errors, trace


def build_cabinet_quote_summaries(
    cabinets: list[CabinetBom],
    items: list[BomItem],
) -> list[dict[str, Any]]:
    """Return one priced line per cabinet while keeping item BOM per cabinet."""
    summaries: list[dict[str, Any]] = []
    for cabinet in cabinets:
        cabinet_items = [item for item in items if item.cabinet_id == cabinet.cabinet_id]
        per_cabinet_total = 0.0
        has_price_gap = False
        for item in cabinet_items:
            if item.unit_price is None or not isinstance(item.quantity, (int, float)):
                has_price_gap = True
                continue
            per_cabinet_total += float(item.unit_price) * float(item.quantity)
        quantity = cabinet.cabinet_quantity
        if quantity is None:
            has_price_gap = True
            quantity = 0.0
        total_price = per_cabinet_total * float(quantity)
        summaries.append({
            "cabinet_id": cabinet.cabinet_id,
            "cabinet_no": cabinet.cabinet_no,
            "cabinet_name": cabinet.cabinet_name,
            "cabinet_label": cabinet_display_name(cabinet.cabinet_no, cabinet.cabinet_name),
            "cabinet_key": cabinet_identity_key(cabinet.cabinet_no, cabinet.cabinet_name, cabinet.cabinet_id),
            "cabinet_type": cabinet.cabinet_type,
            "cabinet_specification": cabinet.cabinet_specification,
            "cabinet_quantity": cabinet.cabinet_quantity,
            "unit_price": round(per_cabinet_total, 2) if not has_price_gap else None,
            "total_price": round(total_price, 2) if not has_price_gap else None,
            "bom_item_count": len(cabinet_items),
            "needs_confirmation": cabinet.needs_confirmation or has_price_gap,
        })
    return summaries
