from __future__ import annotations

import json
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from core.knowledge_base import KnowledgeBase
from core.models import BomItem
from pipeline.cabinet_segmentation import CabinetCrop
from pipeline.fact_extractor import VISION_PROMPT
from services.llm_client import CompatibleChatClient, LlmError, extract_json, image_to_base64_data_url

DEFAULT_UNIT = "item"

BOM_INFERENCE_PROMPT = """
你是一名低压成套配电柜 BOM 工程师。

下面提供的是项目输入附件、一个柜体/配电屏区域的多模态原生识别结果，以及本地知识库的候选规则。请生成完整且可审计的 BOM。

本任务不涉及价格、品牌选型或报价。不要输出分析过程、说明文字或 Markdown，只输出合法 JSON。

====================
一、核心原则
====================

1. 字段优先级严格为：项目输入附件中明确值 > 图纸/原生描述中明确值 > 基于电路和技术要求的模型推断 > 本地知识库候选。低优先级绝不能覆盖高优先级。
2. 项目输入附件或图纸中直接出现的材料必须标记为 drawing_direct；并将 selection_source 标记为 input 或 drawing。
3. 基于柜体结构、电路连接、安装要求推断的材料必须标记为 rule_inferred；selection_source 标记为 model。
4. 只有当前三类来源均不能确定、且本地知识库存在明确匹配规则时，才可以采用知识库候选；标记为 rule_inferred 和 selection_source=database，且必须待确认。
5. 不得虚构输入、图纸、知识库都没有依据的品牌、型号、额定值、截面积、长度、数量或尺寸。
6. 无法可靠确定的字段填写 null，并将 needs_confirmation 设为 true。
7. 不得输出价格、单价、金额、供应商、品牌推荐或替代型号。
8. 相同名称、相同规格、相同用途的材料必须合并为一条 BOM；数量应合并计算。
9. 直接材料和推断材料不得重复。例如图中已经明确标注“保护地线排”，不得再以推断材料重复输出同一地线排。
10. 如果图中出现“*N”“×N”“N个”“N台”“N路”等数量表达，应正确换算并填入 quantity。
11. 若图纸表达的是改造、更换、利旧、预留、拆除或本期新增，必须在 evidence 中保留这一性质；不能将利旧或拆除设备当作新增采购材料。

====================
二、BOM 覆盖范围
====================

请按图纸实际情况，检查并尽可能覆盖以下类别。没有依据的类别不要强行生成。

A. 柜体与机械结构
- 柜体、机架、底座、前后门、侧板、隔板、物理隔断
- 安装板、DIN 导轨、安装支架、设备安装附件

B. 一次主回路材料
- 总进线开关、塑壳断路器、微型断路器、隔离开关、ATS、熔断器、接触器等
- 防雷器、浪涌保护器
- 多功能电表、电流互感器、电压采样元件
- 铜排、母排、分配排、零线排、保护地线排
- 母排绝缘支撑件、母排连接件、母排标识

C. 出线与配电回路材料
- 各类出线断路器、分路开关、端子排
- 出线电缆连接端子、压接端子、接线鼻子
- 零线、地线、回路标识和相序标识

D. 柜内布线与安装辅材
- 柜内动力导线、控制导线、接地连接线
- 线槽、线缆固定条、扎带、线夹、固定卡、线号管、标签
- 接线端子、端子标识、绝缘套管、热缩管
- 接地编织带、接地螺栓、接地连接件

E. 仅在原生描述明确体现相关需求时考虑
- 智能通信接口、采集模块、控制回路元件
- 指示灯、转换开关、按钮、继电器、辅助触点
- 风扇、温控器、照明、插座等柜内附件

====================
三、直接材料识别规则
====================

1. 只要原生描述中明确写出了设备名称、规格、数量、额定电流、极数、型号、尺寸、安装要求或回路用途，就应建立对应 BOM 项。
2. 图中明确写出但没有完整规格的材料仍应输出，例如“防雷器”“交流零线排”“保护地线排”；未知规格填写 null。
3. 图中写明“输出均采用微断开关”“总输入采用塑壳开关”等技术要求时，应将其作为直接材料的类型依据。
4. 同类开关应按规格、极数、电流、用途分组。例如“63A/2P，数量 18 台”和“63A/3P，数量 2 台”应分别输出，不要拆成多条重复记录。
5. 柜体本体、柜体尺寸、物理隔断、底座等明确要求，也应作为直接材料或直接结构项输出。
6. evidence 必须写明对应的原生描述内容或其中可定位的事实，不要只写“图纸显示”。

====================
四、辅材推断规则
====================

1. 只能推断实现原生描述中已明确电路和安装要求所必需的柜内材料。
2. 推断必须有明确依据，并在 evidence 中写清“根据什么图纸事实推断”。
3. 推断材料应优先使用较稳妥、较通用的名称；规格、长度、截面积、数量没有明确依据时不得编造。
4. 对于图中有总开关、多个分路开关和母线分配关系的柜体，可以视情况推断：柜内连接铜排或配电铜排、铜排绝缘支撑件和连接件、内部动力连接导线或连接线、分路接线端子或出线连接端子、线槽、线缆固定件、线号管、回路标签、接地连接导线、接地编织带、接地连接件。
5. 如果技术要求明确提出“电缆沿两侧固定条布置”“线缆套号码管”“设置接地排”“预留上进线孔”等，应将对应辅材作为 rule_inferred，并在 evidence 中引用该要求。
6. 不要因为行业中“通常会有”就添加与当前柜体无直接关系的设备，例如风扇、PLC、UPS、继电器、指示灯、端子排、通信模块等。
7. 推断项的 confidence 通常不得高于 0.75；只有图纸技术要求直接强制该辅材时，才可适当提高。
8. 推断项原则上 needs_confirmation 必须为 true。

====================
五、数量与置信度规则
====================

1. quantity 为图纸明确数量或可由明确数学表达直接计算得到时，填写数字。
2. 对于材料“存在是确定的、数量不确定”的情况，quantity 填 null。
3. 不能把“可能需要若干”写成任意数字。
4. confidence 的取值范围为 0 到 1：
   - 0.90 到 1.00：图中文字直接给出材料、规格和数量。
   - 0.75 到 0.89：图中明确给出材料，但部分规格或数量缺失。
   - 0.50 到 0.74：由明确电路或技术要求推断出的必要辅材。
   - 小于 0.50：信息不足，不应输出为正式 BOM 项；除非作为待确认项且 evidence 明确说明原因。
5. drawing_direct 在材料名称、规格或数量存在缺失时，needs_confirmation 也必须为 true。

====================
六、输出格式
====================

只输出以下 JSON，不要输出任何其他内容：

{
  "cabinet_name": "从原生描述中提取；无法确定则为 null",
  "items": [
    {
      "material_name": "材料名称，不能为空",
      "specification": "规格、型号、电流、极数、尺寸等；无法确定为 null",
      "unit": "台、只、条、套、米、个、项等；无法确定时使用 项",
      "quantity": 0,
      "brand": null,
      "source_type": "drawing_direct 或 rule_inferred",
      "selection_source": "input、drawing、model 或 database",
      "evidence": "该材料来自图纸直接标注，或说明具体推断依据",
      "confidence": 0.0,
      "needs_confirmation": true
    }
  ]
}

====================
七、项目输入附件（优先级最高；仅采用可定位的明确字段）
====================

{project_input_context}

====================
八、本地知识库候选（最低优先级；只可补全缺失项，不可覆盖输入或图纸）
====================

{knowledge_base_context}

====================
九、待处理的柜体原生描述
====================

{raw_multimodal_description}
""".strip()


@dataclass
class CabinetResult:
    cabinet_no: str
    cabinet_name: str | None
    page_number: int
    crop_path: str
    crop_box: tuple[int, int, int, int]
    strategy: str
    raw_description: str = ""
    bom: list[BomItem] | None = None
    error: str | None = None


def _items(cabinet_no: str, payload: dict[str, Any]) -> list[BomItem]:
    result: list[BomItem] = []
    for raw in payload.get("items", []):
        if not isinstance(raw, dict) or not raw.get("material_name"):
            continue
        source_type = raw.get("source_type")
        if source_type not in {"drawing_direct", "rule_inferred"}:
            source_type = "rule_inferred"
        selection_source = str(raw.get("selection_source") or "model").lower()
        if selection_source not in {"input", "drawing", "model", "database"}:
            selection_source = "model"
        result.append(BomItem(
            item_id=uuid.uuid4().hex[:10], cabinet_no=cabinet_no,
            material_name=str(raw["material_name"]), specification=raw.get("specification") or None,
            unit=str(raw.get("unit") or DEFAULT_UNIT), quantity=raw.get("quantity"),
            brand=raw.get("brand") or None, source_type=source_type,
            evidence=str(raw.get("evidence") or "No evidence provided."),
            confidence=float(raw.get("confidence", 0) or 0),
            needs_confirmation=bool(raw.get("needs_confirmation", source_type == "rule_inferred")),
            selection_source=selection_source,
        ))
    return result


def _response_payloads(response: str) -> list[dict[str, Any]]:
    value = response.strip()
    if value.startswith("```"):
        value = "\n".join(line for line in value.splitlines() if not line.strip().startswith("```"))
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return [extract_json(response)]
    if isinstance(parsed, dict):
        return [parsed]
    if isinstance(parsed, list) and all(isinstance(item, dict) for item in parsed):
        return parsed
    raise LlmError("模型输出 JSON 顶层必须是对象或对象数组")


def _request_bom_json(
    text: CompatibleChatClient,
    prompt: str,
) -> tuple[str, list[str]]:
    """Request BOM JSON and retry once with a compact repair instruction."""
    errors: list[str] = []
    try:
        response = text.chat([{"role": "user", "content": prompt}])
        if response and response.strip():
            _response_payloads(response)
            return response, errors
        errors.append("首次文本模型响应为空")
    except LlmError as exc:
        errors.append(f"首次 BOM JSON 解析失败: {exc}")
    repair_prompt = (
        "请重新输出上一个任务的结果。只允许输出一个合法 JSON 对象，"
        "不要 Markdown、不要解释、不要思考过程。若信息不足，items 使用空数组。"
        "必须以 { 开始、以 } 结束。原任务如下：\n" + prompt
    )
    response = text.chat([{"role": "user", "content": repair_prompt}])
    if not response or not response.strip():
        raise LlmError("; ".join(errors + ["重试后模型响应仍为空"]))
    _response_payloads(response)
    errors.append("已使用 JSON 修复重试")
    return response, errors


def _process_one(
    crop: CabinetCrop,
    vision: CompatibleChatClient | None,
    text: CompatibleChatClient | None,
    offline: bool,
    output_dir: Path,
    project_input_context: str,
    knowledge_base: KnowledgeBase | None,
) -> list[CabinetResult]:
    cabinet_no = f"P{crop.page_number:02d}_{crop.cabinet_id}"
    cabinet_dir = output_dir / cabinet_no
    cabinet_dir.mkdir(parents=True, exist_ok=True)
    image_path = cabinet_dir / "01_cabinet_crop.png"
    image_path.write_bytes(crop.image_path.read_bytes())
    result = CabinetResult(cabinet_no, None, crop.page_number, str(image_path), crop.box, crop.strategy, bom=[])
    try:
        if offline or not vision:
            raise RuntimeError("Multimodal model is unavailable.")
        messages = [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": image_to_base64_data_url(image_path, 0)}},
            {"type": "text", "text": VISION_PROMPT},
        ]}]
        raw = vision.chat(messages)
        result.raw_description = raw
        (cabinet_dir / "02_multimodal_raw_description.txt").write_text(raw, encoding="utf-8")
        if not text:
            raise RuntimeError("Text model is unavailable; BOM inference was skipped.")
        knowledge_context = knowledge_base.prompt_context(raw, project_input_context) if knowledge_base else "本地知识库未配置。"
        prompt = (BOM_INFERENCE_PROMPT
            .replace("{project_input_context}", project_input_context)
            .replace("{knowledge_base_context}", knowledge_context)
            .replace("{raw_multimodal_description}", raw))
        (cabinet_dir / "03_bom_prompt.txt").write_text(prompt, encoding="utf-8")
        response, request_notes = _request_bom_json(text, prompt)
        if request_notes:
            (cabinet_dir / "04_text_bom_request_diagnostics.txt").write_text(
                "；".join(request_notes), encoding="utf-8"
            )
        (cabinet_dir / "04_text_bom_response.txt").write_text(response, encoding="utf-8")
        payloads = _response_payloads(response)
        results: list[CabinetResult] = []
        for index, payload in enumerate(payloads, start=1):
            item_no = cabinet_no if len(payloads) == 1 else f"{cabinet_no}_{index:02d}"
            cabinet_name = payload.get("cabinet_name")
            item_result = CabinetResult(
                item_no,
                str(cabinet_name).strip() if cabinet_name else None,
                crop.page_number,
                str(image_path),
                crop.box,
                crop.strategy,
                raw,
                _items(item_no, payload),
            )
            target_dir = cabinet_dir if len(payloads) == 1 else output_dir / item_no
            target_dir.mkdir(parents=True, exist_ok=True)
            if len(payloads) > 1:
                (target_dir / "01_cabinet_crop.png").write_bytes(image_path.read_bytes())
                (target_dir / "02_multimodal_raw_description.txt").write_text(raw, encoding="utf-8")
                (target_dir / "03_bom_prompt.txt").write_text(prompt, encoding="utf-8")
                (target_dir / "04_text_bom_response.txt").write_text(response, encoding="utf-8")
            (target_dir / "05_bom.json").write_text(
                json.dumps({
                    "cabinet_no": item_result.cabinet_no,
                    "cabinet_name": item_result.cabinet_name,
                    "items": [asdict(item) for item in item_result.bom or []],
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            (target_dir / "00_manifest.json").write_text(
                json.dumps(asdict(item_result), ensure_ascii=False, indent=2, default=str), encoding="utf-8"
            )
            results.append(item_result)
        return results
    except (LlmError, RuntimeError, ValueError) as exc:
        result.error = str(exc)
    (cabinet_dir / "00_manifest.json").write_text(
        json.dumps(asdict(result), ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return [result]


def process_cabinets(
    crops: list[CabinetCrop],
    vision: CompatibleChatClient | None,
    text: CompatibleChatClient | None,
    offline: bool,
    output_dir: Path,
    workers: int,
    project_input_context: str = "",
    knowledge_base: KnowledgeBase | None = None,
) -> tuple[list[CabinetResult], list[BomItem], list[str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[CabinetResult] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(
            _process_one, crop, vision, text, offline, output_dir,
            project_input_context, knowledge_base,
        ) for crop in crops]
        for future in as_completed(futures):
            results.extend(future.result())
    results.sort(key=lambda item: item.cabinet_no)
    items = [bom for result in results for bom in (result.bom or [])]
    errors = [f"{result.cabinet_no}: {result.error}" for result in results if result.error]
    (output_dir / "cabinet_results.json").write_text(
        json.dumps([asdict(result) for result in results], ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return results, items, errors
