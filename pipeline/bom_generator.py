from __future__ import annotations

import json
import uuid
from typing import Any

from core.models import BomItem, Cabinet, DrawingFact
from services.llm_client import CompatibleChatClient, LlmError


RULES = {
    "direct": "仅将图纸明确标注的柜体、元件、型号、规格和数量归入 drawing_direct。",
    "inferred": "可根据柜型、进出线方式和已识别元件推断辅材，但必须标记 rule_inferred，并说明推理依据。",
    "forbidden": "禁止凭空生成品牌、型号、额定值和数量；不确定字段使用 null 或待确认。",
}


INFER_PROMPT = """
你是低压成套电气 BOM 推理器。输入是多模态模型已经抽取的图纸事实，不要重新猜测图纸中没有出现的事实。
请依据给定行业规则补充合理的柜内辅材和装配材料。必须输出 JSON：
{"items":[{"cabinet_no":"","material_name":"","specification":null,"unit":"","quantity":null,"brand":null,"evidence":"","confidence":0.0}]}
直接出现在事实中的材料不能重复添加；推断材料必须有 evidence，不能给出价格。
""".strip()


def _new_id() -> str:
    return uuid.uuid4().hex[:10]


def _direct_items(facts: DrawingFact) -> list[BomItem]:
    items: list[BomItem] = []
    for cabinet in facts.cabinets:
        if cabinet.cabinet_type and cabinet.cabinet_type != "待识别":
            items.append(BomItem(
                item_id=_new_id(),
                cabinet_no=cabinet.cabinet_no,
                material_name=cabinet.cabinet_type,
                cabinet_name=cabinet.cabinet_name,
                cabinet_type=cabinet.cabinet_type,
                cabinet_specification=cabinet.dimension,
                specification=cabinet.dimension or cabinet.rated_current,
                unit="台",
                quantity=cabinet.quantity,
                brand=None,
                source_type="drawing_direct",
                evidence="；".join(item.detail for item in cabinet.evidence) or "多模态模型识别的柜体事实",
                confidence=cabinet.confidence,
                needs_confirmation=cabinet.needs_confirmation or cabinet.quantity is None,
            ))
        for component in cabinet.components:
            if not isinstance(component, dict) or not component.get("name"):
                continue
            items.append(BomItem(
                item_id=_new_id(),
                cabinet_no=cabinet.cabinet_no,
                material_name=str(component.get("name")),
                cabinet_name=cabinet.cabinet_name,
                cabinet_type=cabinet.cabinet_type,
                cabinet_specification=cabinet.dimension,
                specification=component.get("specification") or component.get("model"),
                unit="只",
                quantity=component.get("quantity"),
                brand=component.get("brand") or None,
                source_type="drawing_direct",
                evidence=str(component.get("evidence") or "图纸直接标注"),
                confidence=cabinet.confidence,
                needs_confirmation=component.get("quantity") is None or cabinet.needs_confirmation,
            ))
    return items


def _facts_payload(facts: DrawingFact) -> dict[str, Any]:
    return {
        "project_name": facts.project_name,
        "drawing_title": facts.drawing_title,
        "cabinets": [
            {
                "cabinet_no": item.cabinet_no,
                "cabinet_name": item.cabinet_name,
                "cabinet_type": item.cabinet_type,
                "quantity": item.quantity,
                "rated_current": item.rated_current,
                "dimension": item.dimension,
                "incoming_method": item.incoming_method,
                "outgoing_method": item.outgoing_method,
                "components": item.components,
                "notes": item.notes,
            }
            for item in facts.cabinets
        ],
        "wiring": facts.wiring,
        "notes": facts.notes,
    }


def _inferred_items(
    facts: DrawingFact,
    client: CompatibleChatClient | None,
    offline: bool,
    trace: dict[str, Any] | None = None,
) -> tuple[list[BomItem], list[str]]:
    if not facts.cabinets:
        return [], ["没有可供文本模型推理的柜体事实。"]
    if offline or not client:
        return [], ["文本模型未配置，未执行行业规则推理。"]
    prompt = f"{INFER_PROMPT}\n\n行业规则：{json.dumps(RULES, ensure_ascii=False)}\n\n图纸事实：{json.dumps(_facts_payload(facts), ensure_ascii=False)}"
    if trace is not None:
        trace["inference_prompt"] = prompt
    try:
        response, data = client.chat_json([{"role": "user", "content": prompt}])
        if trace is not None:
            trace["inference_response"] = response
    except LlmError as exc:
        return [], [str(exc)]
    items: list[BomItem] = []
    for raw in data.get("items", []):
        if not isinstance(raw, dict) or not raw.get("material_name"):
            continue
        confidence = float(raw.get("confidence", 0) or 0)
        items.append(BomItem(
            item_id=_new_id(),
            cabinet_no=str(raw.get("cabinet_no") or "项目级"),
            material_name=str(raw["material_name"]),
            cabinet_name=raw.get("cabinet_name") or None,
            cabinet_type=raw.get("cabinet_type") or None,
            cabinet_specification=raw.get("cabinet_specification") or None,
            specification=raw.get("specification") or None,
            unit=str(raw.get("unit") or "项"),
            quantity=raw.get("quantity"),
            brand=raw.get("brand") or None,
            source_type="rule_inferred",
            evidence=str(raw.get("evidence") or "文本模型依据图纸事实推理"),
            confidence=confidence,
            needs_confirmation=True,
        ))
    return items, []


def generate_bom(
    facts: DrawingFact,
    text_client: CompatibleChatClient | None,
    offline: bool,
    trace: dict[str, Any] | None = None,
) -> tuple[list[BomItem], list[str]]:
    direct = _direct_items(facts)
    if trace is not None:
        trace["drawing_direct_items"] = [item.__dict__ for item in direct]
    inferred, errors = _inferred_items(facts, text_client, offline, trace)
    if trace is not None:
        trace["rule_inferred_items"] = [item.__dict__ for item in inferred]
    if not direct and not inferred:
        inferred = [BomItem(
            item_id=_new_id(),
            cabinet_no="待识别",
            material_name="图纸事实待识别",
            specification=None,
            unit="项",
            quantity=None,
            source_type="system_placeholder",
            evidence="当前尚未获得多模态模型输出，不能安全生成具体物料",
            confidence=0.0,
            needs_confirmation=True,
        )]
    return direct + inferred, errors


def validate_bom(items: list[BomItem]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for item in items:
        if item.quantity is None:
            issues.append({"level": "high", "cabinet_no": item.cabinet_no, "material_name": item.material_name, "message": "数量缺失，不能直接进入正式报价。"})
        if item.needs_confirmation:
            issues.append({"level": "medium", "cabinet_no": item.cabinet_no, "material_name": item.material_name, "message": "该行需要人工确认。"})
    return issues
