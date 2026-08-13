from __future__ import annotations

import json
import re
from typing import Any

from core.knowledge_base import KnowledgeBase
from core.models import BomItem
from services.llm_client import CompatibleChatClient, LlmError, extract_json


SELECTION_PROMPT = """
你是低压成套配电柜的元器件选型工程师。请为下面缺少明确品牌或型号的 BOM 项，
根据项目输入、图纸事实和本地产品目录，直接给出一个“预算默认选型”。

这不是正式采购承诺，但不能只返回“候选”“未指定”“不知道”或多个品牌。
每个 item_id 都必须选择一个具体的单一品牌和一个可报价的系列/型号或定制规格；
柜体、母排、线槽等定制/通用材料也必须编出一个真实品牌和型号/规格，
例如“施耐德电气 + PrismaSeT P”或“菲尼克斯电气 + UK5N”。
禁止返回“国产通用件”“成套柜厂家”“柜体厂家自制”等类别词作为品牌。

优先级：
1. 项目输入和图纸已经明确的品牌、型号、规格不能覆盖；
2. 本地目录中的产品系列优先；
3. 没有目录匹配时，按额定电流、极数、功能和常见工程方案选择一个可报价的系列；
4. 不要改变数量、单位和已有额定值；
5. 选择结果用于初步预算，必须标记 needs_confirmation=true。

只输出合法 JSON：
{"items":[{"item_id":"","brand":"施耐德电气","model":"PrismaSeT P或具体系列",
 "confidence":0.0,
 "reason":"","needs_confirmation":true}]}

项目输入：
{project_input}

本地目录/规则：
{knowledge_context}

待选型 BOM：
{items}
""".strip()


def _usable(value: Any) -> str:
    value = str(value or "").strip()
    if not value or any(token in value for token in (
        "候选", "未确定", "未指定", "null", "None", "预算默认厂商",
        "默认厂商", "预算厂商", "通用厂商", "国产通用件",
    )):
        return ""
    return value


def _has_concrete_model(value: Any) -> bool:
    text = _usable(value)
    if not text:
        return False
    # A bare rating or a prose requirement is not a selected catalogue model.
    if re.fullmatch(r"\d{1,4}\s*A\s*[/／]\s*\d\s*P", text, re.IGNORECASE):
        return False
    if re.fullmatch(r"(?:不小于|不少于)\s*\d{1,4}\s*kA", text, re.IGNORECASE):
        return False
    if any(token in text for token in (
        "具备", "按图纸", "未指定型号", "规格未标注", "预算暂定",
        "项目指定", "通用成套辅材", "按规范核定", "规格按",
    )):
        return False
    return bool(re.search(r"[A-Za-z]", text))


def _merge_rating_and_model(existing: str | None, model: str) -> str:
    existing_text = str(existing or "").strip()
    model_text = str(model or "").strip()
    if not existing_text:
        return model_text
    if not model_text or model_text.casefold() in existing_text.casefold():
        return existing_text
    rating = re.search(r"\d{1,4}\s*A\s*[/／]\s*\d\s*P", existing_text, re.IGNORECASE)
    if rating:
        return f"{rating.group(0)}；{model_text}"
    return model_text


def _is_selectable(item: BomItem) -> bool:
    if item.procurement_scope in {"reuse", "removal"}:
        return False
    text = f"{item.material_name} {item.specification or ''}".casefold()
    high_value = (
        "断路器", "开关", "ats", "双电源", "防雷", "浪涌", "电表",
        "仪表", "接触器", "继电器", "变频器", "软起", "控制器",
    )
    return any(token in text for token in high_value)


def select_missing_models(
    items: list[BomItem],
    client: CompatibleChatClient | None,
    knowledge_base: KnowledgeBase,
    project_input: str,
    offline: bool = False,
) -> tuple[list[BomItem], list[str], dict[str, Any]]:
    """Let the text model make one auditable selection for missing main parts."""
    trace: dict[str, Any] = {"enabled": bool(client) and not offline, "selected": []}
    errors: list[str] = []
    candidates = [
        item for item in items
        if _is_selectable(item)
        and (not _usable(item.brand) or not _has_concrete_model(item.specification))
    ]
    if not candidates:
        trace["skipped_reason"] = "没有缺少品牌/型号的主元件"
        return items, errors, trace
    if offline or not client:
        trace["skipped_reason"] = "文本模型未配置或离线模式"
        return items, errors, trace

    payload = [
        {
            "item_id": item.item_id,
            "material_name": item.material_name,
            "specification": item.specification,
            "brand": item.brand,
            "unit": item.unit,
            "quantity": item.quantity,
            "evidence": item.evidence,
        }
        for item in candidates
    ]
    context = "\n".join(
        knowledge_base.prompt_context(
            f"{item.material_name} {item.specification or ''}",
            project_input,
            limit=5000,
        )
        for item in candidates[:12]
    )
    prompt = SELECTION_PROMPT.replace("{project_input}", project_input[:24000]).replace(
        "{knowledge_context}", context[:30000]
    ).replace("{items}", json.dumps(payload, ensure_ascii=False))
    trace["prompt"] = prompt
    try:
        response = client.chat([{"role": "user", "content": prompt}])
        trace["response"] = response
        data = extract_json(response)
    except (LlmError, ValueError, TypeError) as exc:
        errors.append(f"文本模型选型失败: {exc}")
        return items, errors, trace

    by_id = {item.item_id: item for item in candidates}
    for row in data.get("items", []):
        if not isinstance(row, dict):
            continue
        item = by_id.get(str(row.get("item_id")))
        if not item:
            continue
        brand = _usable(row.get("brand"))
        model = _usable(row.get("model"))
        changed: list[str] = []
        if not _usable(item.brand) and brand:
            item.brand = brand
            changed.append(f"品牌={brand}")
        if not _has_concrete_model(item.specification) and model:
            item.specification = _merge_rating_and_model(item.specification, model)
            changed.append(f"型号={model}")
        if not changed:
            continue
        item.selection_source = "model"
        item.needs_confirmation = True
        try:
            confidence = min(max(float(row.get("confidence", 0.55) or 0.55), 0.35), 0.80)
        except (TypeError, ValueError):
            confidence = 0.55
        item.confidence = max(item.confidence, confidence)
        reason = str(row.get("reason") or "文本模型根据额定值、用途和工程常用系列选择")
        item.evidence = f"{item.evidence}; 文本模型预算默认选型：{reason}".strip("; ")
        trace["selected"].append({
            "item_id": item.item_id,
            "brand": item.brand,
            "model": item.specification,
            "reason": reason,
        })
    if not trace["selected"]:
        trace["skipped_reason"] = "模型未返回可应用的单一品牌/型号"
    return items, errors, trace
