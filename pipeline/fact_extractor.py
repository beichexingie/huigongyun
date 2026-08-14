from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.models import Cabinet, DrawingFact, Evidence
from services.llm_client import CompatibleChatClient, LlmError, image_to_base64_data_url


VISION_PROMPT = """
请阅读这张配电图纸，并按柜体/配电屏区域分别输出识别结果。

当前任务仅用于图纸信息提取。不要生成 BOM、报价或材料推理；不要补全、猜测、纠错或修改图中没有明确显示的信息。

对每一个可识别的柜体或配电屏，严格按以下两部分输出：

【柜体/区域 N：图中原始名称】

一、该柜体图纸全部文字完整提取
- 先写柜体名称、图面位置、柜号、数量、尺寸等图中明确标注的信息。
- 然后完整、逐行、原样抄录该柜体区域内的所有可辨认文字。
- 根据该柜体区域在当前图纸中实际出现的标题、分区、回路、说明和标注来组织文字；可使用“图纸标题”“柜体标题”“一次系统图文字”“设备制作要求”“备注”“标题栏”等实际存在的栏目。不要预设图纸中未出现的结构。
- “设备制作要求”“说明”“技术要求”等连续段落必须尽量按图中原文完整连续抄录，不得改写、概括、纠错、合并或遗漏。
- 必须包括设备名称、型号、规格、电流、电压、极数、数量、回路编号、线路去向、设备旁小字、备注、品牌要求和技术说明。
- 数字、字母、单位、符号、斜杠和型号必须原样保留，例如：250A/3P、40kA、QF1、UPS1。
- 无法辨认的文字在对应位置写：[无法辨认]；不要猜测。

二、电路排布与元器件记录
- 按图中实际位置和线路顺序，详细、具体、专业地描述该柜体内的电路排布。
- 写清进线、总开关、仪表、ATS、防雷器、母排、出线开关、接地排、端子排和其他可见元器件的上/下/左/右位置、排列方式和图中明确画出的连接顺序。
- 只描述图中实际画出或明确标注的线路、连接、分支和排列关系；图中未明确表示的内容写：[图中未明确表示]。
- 元器件按“相同名称 + 相同规格 + 相同功能/位置”合并记录，不要逐个重复列出相同元器件。
- 每一类合并后的元器件按以下格式记录：
  - 图上原始名称：
  - 数量：
  - 图上标注的型号、规格、电流、电压、极数、容量：
  - 所属回路或线路去向：
  - 图面位置与排布：
  - 元器件附近的小字和备注：
- 如果同类元器件的规格、回路去向或位置不同，按差异分组记录；不要强行合并。
- 看不清的数量、型号、规格或线路关系写：[无法辨认]，不要推断。

请依次完成所有柜体/配电屏区域的识别。
""".strip()


STRUCTURE_PROMPT = """
You are a low-voltage drawing information organizer. Convert the drawing analysis below into JSON.
Use only explicit information from the source text. Do not infer missing fields. Use null when uncertain.
cabinet_no must be the real cabinet number printed in the drawing. Never use a page number, image file name, Region ID, or generated internal identifier. If no real cabinet number is visible, use "待确认柜号".
Return JSON only.
{
  "project_name": null,
  "drawing_title": null,
  "cabinets": [{
    "cabinet_no": "",
    "cabinet_name": null,
    "cabinet_type": "",
    "quantity": null,
    "rated_current": null,
    "dimension": null,
    "incoming_method": null,
    "outgoing_method": null,
    "components": [{"name":"", "model":null, "specification":null, "quantity":null, "brand":null, "evidence":""}],
    "notes": [],
    "evidence": [{"detail":"", "page":null, "confidence":0.0}],
    "confidence": 0.0
  }],
  "wiring": [],
  "notes": []
}
""".strip()


def _cabinet(raw: dict[str, Any], fallback_no: str) -> Cabinet:
    confidence = float(raw.get("confidence", 0) or 0)
    evidence = [
        Evidence(
            source="multimodal_text_structured",
            detail=str(item.get("detail", "")),
            page=item.get("page"),
            confidence=float(item.get("confidence", 0) or 0),
        )
        for item in raw.get("evidence", [])
        if isinstance(item, dict)
    ]
    return Cabinet(
        cabinet_no=str(raw.get("cabinet_no") or fallback_no),
        cabinet_name=raw.get("cabinet_name") or None,
        cabinet_type=str(raw.get("cabinet_type") or "待识别"),
        quantity=raw.get("quantity"),
        rated_current=raw.get("rated_current") or None,
        dimension=raw.get("dimension") or None,
        incoming_method=raw.get("incoming_method") or None,
        outgoing_method=raw.get("outgoing_method") or None,
        components=raw.get("components") if isinstance(raw.get("components"), list) else [],
        notes=raw.get("notes") if isinstance(raw.get("notes"), list) else [],
        evidence=evidence,
        confidence=confidence,
        needs_confirmation=confidence < 0.85,
    )


def normalize_facts(data: dict[str, Any], pages: int, source_text: str) -> DrawingFact:
    raw_cabinets = data.get("cabinets") if isinstance(data.get("cabinets"), list) else []
    used_numbers: dict[str, int] = {}
    cabinets: list[Cabinet] = []
    for index, item in enumerate(raw_cabinets, start=1):
        if not isinstance(item, dict):
            continue
        base_no = str(item.get("cabinet_no") or "").strip()
        if not base_no or base_no.startswith("P") and "_auto_" in base_no:
            base_no = "待确认柜号"
        used_numbers[base_no] = used_numbers.get(base_no, 0) + 1
        cabinet_no = base_no if used_numbers[base_no] == 1 else f"{base_no}-{used_numbers[base_no]}"
        cabinets.append(_cabinet(item, cabinet_no))
    return DrawingFact(
        project_name=data.get("project_name"),
        drawing_title=data.get("drawing_title"),
        pages=pages,
        cabinets=cabinets,
        wiring=data.get("wiring") if isinstance(data.get("wiring"), list) else [],
        notes=data.get("notes") if isinstance(data.get("notes"), list) else [],
        raw_response=json.dumps({"vision_analysis": source_text, "structured": data}, ensure_ascii=False),
        status="recognized",
    )


def extract_facts(
    images: list[Path],
    project: str,
    multimodal_client: CompatibleChatClient | None,
    text_client: CompatibleChatClient | None,
    offline: bool,
    max_image_dimension: int = 0,
    jpeg_quality: int = 88,
    trace: dict[str, Any] | None = None,
) -> DrawingFact:
    if offline or not multimodal_client or not images:
        return DrawingFact(
            project_name=project,
            pages=len(images),
            status="waiting_for_model",
            errors=["未获得多模态模型图纸分析结果"],
        )

    content: list[dict[str, Any]] = [
        {"type": "image_url", "image_url": {"url": image_to_base64_data_url(image, max_image_dimension, jpeg_quality)}}
        for image in images
    ]
    content.append({"type": "text", "text": VISION_PROMPT})
    if trace is not None:
        trace["vision_prompt"] = VISION_PROMPT
        trace["vision_image_count"] = len(images)
        trace["vision_image_paths"] = [str(image) for image in images]
    try:
        vision_text = multimodal_client.chat([{"role": "user", "content": content}], stream=True)
    except LlmError as exc:
        return DrawingFact(project_name=project, pages=len(images), status="model_error", errors=[str(exc)])
    if trace is not None:
        trace["vision_response"] = vision_text

    if not text_client:
        return DrawingFact(
            project_name=project,
            pages=len(images),
            raw_response=vision_text,
            status="vision_only",
            errors=["文本模型未配置，无法将视觉结果结构化"],
        )

    try:
        structure_prompt = f"{STRUCTURE_PROMPT}\n\nDrawing analysis:\n{vision_text}"
        if trace is not None:
            trace["structure_prompt"] = structure_prompt
        structured_response, structured_data = text_client.chat_json([{"role": "user", "content": structure_prompt}])
        if trace is not None:
            trace["structure_response"] = structured_response
        return normalize_facts(structured_data, len(images), vision_text)
    except LlmError as exc:
        return DrawingFact(
            project_name=project,
            pages=len(images),
            raw_response=vision_text,
            status="structure_error",
            errors=[str(exc)],
        )
