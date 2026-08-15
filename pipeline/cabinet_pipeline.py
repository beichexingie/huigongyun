from __future__ import annotations

import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from core.knowledge_base import KnowledgeBase
from core.models import BomItem, bom_item_to_component_dict, bom_item_to_bom_dict
from pipeline.cabinet_segmentation import CabinetCrop
from pipeline.fact_extractor import VISION_PROMPT
from services.llm_client import CompatibleChatClient, LlmError, extract_json, image_to_base64_data_url

DEFAULT_UNIT = "item"

BOM_INFERENCE_PROMPT = """
你是一名低压电气成套配电柜BOM 清算的工作人员。

下面提供的是项目输入附件、一个柜体/配电屏区域的多模态原生识别结果，以及本地知识库的候选规则。请生成当前采购范围内完整且可审计的 关于电柜的完整材料清单，完整列出低压电柜的元器件清单。

本任务不涉及价格、品牌选型或报价。不要输出分析过程、说明文字或 Markdown，只输出合法 JSON。

====================
一、核心原则
====================

1. 字段优先级严格为：项目输入附件中明确值 > 图纸/原生描述中明确值 > 基于电路和技术要求的模型推断 > 本地知识库候选。低优先级绝不能覆盖高优先级。
2. 项目输入附件或图纸中直接出现的材料必须标记为 drawing_direct；并将 selection_source 标记为 input 或 drawing。
3. 基于柜体结构、电路连接、安装要求推断的材料必须标记为 rule_inferred；selection_source 标记为 model。
4. 当前三类来源均不能确定时，必须给出一个真实存在的单一品牌和可报价的系列/型号或定制规格；不得输出“候选”“未确定”“未指定”“国产通用件”“成套柜厂家”“柜体厂家自制”或空品牌。定制柜体可按常见成套品牌给出如“施耐德电气 PrismaSeT P”，端子可给出“菲尼克斯电气 UK5N”，导线可给出“远东电缆 BVR”；均须在 evidence 中注明“预算默认，可人工替换”。
5. 不得把预算默认值伪装成输入或图纸事实；额定值、数量、尺寸等仍只能来自输入、图纸或明确推理。没有依据的数值使用“按图纸/规范核定”的文字规格，不要编造数值。
6. 对于无法可靠确定的字段，使用可报价的预算默认文字，不使用 null；needs_confirmation 设为 true。
7. 不得输出价格、单价、金额、供应商、品牌推荐或替代型号。
8. 相同名称、相同规格、相同用途的材料必须合并为一条 BOM；数量应合并计算。
9. 直接材料和推断材料不得重复。例如图中已经明确标注“保护地线排”，不得再以推断材料重复输出同一地线排。
10. 如果图中出现“*N”“×N”“N个”“N台”“N路”等数量表达，应正确换算并填入 quantity。
11. 若图纸表达的是改造、更换、利旧、预留、拆除或本期新增，必须在 evidence 中保留这一性质；不能将利旧或拆除设备当作新增采购材料。
12. 当前输入一次只描述一个“柜体/区域”。不得忽略其中的母排、出线回路和必要柜内辅材；若图中直接描述了母排或多个回路，至少在 BOM 中保留相应主回路材料或其明确推断依据。
13. 先判断采购范围：若项目输入或图纸明确写有“本期更换、仅更换、改造、新增、利旧、保留、拆除”等变更性质，进入变更清单模式，只输出本期需要采购/更换/新增的材料。背景中已有的柜体、母排、未变更开关和辅材不得列入采购 BOM。
14. “本期更换为250A/3P”表示采购更换后的250A/3P元件；原160A/3P只作为 evidence 中的旧规格，不另列采购行。利旧、保留、拆除项默认不报价。
15. cabinet_no、cabinet_name要符合低压电气成套设备的命名规则，第一原则是从图纸的原生描述中直接提取，若是没有明确标注的图纸或原生描述，可以适当地根据低压电气成套设备的命名规则进行推断，同时在evidence简要说明使用推断命名。

====================
二、BOM 覆盖范围
====================

请按图纸实际情况，检查并尽可能覆盖以下类别。没有依据的类别不要强行生成。

A. 柜体与机械结构
- 柜体、机架、底座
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

F. 其他与低压电气成套设备有关的元器件材料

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
  "cabinet_no": "图中明确标注的真实柜号；不得使用图片文件名、Region ID 或 Pxx_auto_xx 等内部编号；无法确定时为 待确认柜号",
  "cabinet_name": "从原生描述中提取的柜体名称或用途或者根据图纸推断；无法确定则为 null",
  "cabinet_type": "柜型或系列，例如 BlokSeT、MNS、GGD；无法确定则为 null",
  "cabinet_specification": "柜体尺寸、防护等级等柜体规格；无法确定则为 null",
  "cabinet_quantity": 1,
  "items": [
    {
      "material_name": "材料名称，不能为空",
      "specification": "规格、型号、电流、极数、尺寸等；无法确定为 null",
      "unit": "台、只、条、套、米、个、项等；无法确定时使用 项",
      "quantity": 0,
      "brand": null,
      "evidence": "可选；仅在有明确图纸依据时输出"
    }
  ]
}

====================
七、项目输入附件
（这是从完整图纸里面提取出来的文字信息，作为BOM生成的辅助信息，帮助进一步识别柜体数量，元器件规格型号等）
====================

{project_input_context}

====================
CAD global auxiliary context. Use it only to supplement the current Region BOM; do not override explicit Region evidence.
====================

{cad_global_context}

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
    cabinet_quantity: float | None = None
    cabinet_type: str | None = None
    cabinet_specification: str | None = None
    cabinet_id: str | None = None


def _procurement_scope(raw: dict[str, Any]) -> str:
    value = str(raw.get("procurement_scope") or "").strip().lower()
    if value in {"new_purchase", "replacement", "addition", "reuse", "removal"}:
        return value
    evidence = " ".join(str(raw.get(field) or "") for field in ("evidence", "material_name", "specification"))
    if any(token in evidence for token in ("利旧", "保留", "不在本次范围")):
        return "reuse"
    if any(token in evidence for token in ("拆除", "取消")):
        return "removal"
    if any(token in evidence for token in ("更换", "替换", "改造")):
        return "replacement"
    if "新增" in evidence:
        return "addition"
    return "new_purchase"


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
            cabinet_name=payload.get("cabinet_name") or None,
            cabinet_type=payload.get("cabinet_type") or None,
            cabinet_specification=payload.get("cabinet_specification") or None,
            unit=str(raw.get("unit") or DEFAULT_UNIT), quantity=raw.get("quantity"),
            brand=raw.get("brand") or None, source_type=source_type,
            evidence=str(raw.get("evidence") or ""),
            confidence=float(raw.get("confidence", 0) or 0),
            needs_confirmation=bool(raw.get("needs_confirmation", source_type == "rule_inferred")),
            selection_source=selection_source,
            procurement_scope=_procurement_scope(raw),
        ))
    return result


def _business_cabinet_no(value: Any) -> str:
    cabinet_no = str(value or "").strip()
    if not cabinet_no or re.fullmatch(r"P\d+_(?:auto_)?\d+_[A-Za-z0-9_\-]+", cabinet_no):
        return "待确认柜号"
    return cabinet_no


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


def _raw_regions(raw: str) -> list[str]:
    """Split a vision response containing several cabinet regions.

    Page-level crop fallback can legitimately contain two or more cabinets.
    Asking one text-model call to process all of them made it easy for the
    model to silently return only the first cabinet.  The vision prompt has a
    stable ``【柜体/区域 n：...】`` marker, so split on that marker and run the
    existing BOM inference once per region instead.
    """
    markers = list(re.finditer(r"(?=【柜体/区域\s*(\d+)\s*[：:])", raw))
    if len(markers) < 2:
        return [raw]
    regions: list[str] = []
    signatures: set[tuple[str, str]] = set()
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(raw)
        region = raw[marker.start():end].strip()
        if not region:
            continue
        # Some vision responses repeat exactly the same region twice and even
        # reuse the same marker number.  Remove only that proven duplicate;
        # identical-looking cabinets with distinct marker numbers remain
        # separate physical cabinets.
        normalized = re.sub(r"^【柜体/区域[^】]+】\s*", "", region)
        normalized = re.sub(r"(?m)^\s*\d+\s*[.、]\s*", "", normalized)
        normalized = re.sub(r"\s+", "", normalized)
        signature = (marker.group(1), normalized)
        if signature in signatures:
            continue
        signatures.add(signature)
        regions.append(region)
    return regions or [raw]


def _request_bom_json(
    text: CompatibleChatClient,
    prompt: str,
) -> tuple[str, list[str]]:
    """Request BOM JSON with two bounded repair retries for malformed model output."""
    errors: list[str] = []
    request_prompt = prompt
    for attempt in range(1, 4):
        try:
            response = text.chat([{"role": "user", "content": request_prompt}])
            if not response or not response.strip():
                raise LlmError("模型响应为空")
            _response_payloads(response)
            if attempt > 1:
                errors.append(f"第 {attempt} 次请求返回有效 JSON")
            return response, errors
        except (LlmError, ValueError, TypeError) as exc:
            errors.append(f"第 {attempt} 次 BOM JSON 请求失败: {exc}")
            if attempt == 3:
                break
            request_prompt = (
                "上一次输出无法被系统解析。请重新完成下面的柜体 BOM 任务。"
                "只允许输出一个合法 JSON 对象，不要 Markdown、不要说明、不要思考过程。"
                "对象必须包含 cabinet_name 和 items；信息不足时 items 使用空数组；"
                "输出必须以 { 开始、以 } 结束。原任务如下：\n"
                + prompt
            )
    raise LlmError("；".join(errors))


def _normal_cabinet_name(value: str) -> str:
    value = re.sub(r"[（(].*?[）)]", "", value or "")
    value = re.sub(r"(?:东|西|南|北|一|二|三|四|五|六|七|八|九|十)[侧区]?$", "", value.strip())
    return value.strip()


def _is_column_head_section(result: CabinetResult) -> bool:
    name = result.cabinet_name or ""
    raw = result.raw_description or ""
    return (
        "列头柜" in name
        and bool(re.search(r"(?:区域名称|区域)\s*[：:]?\s*[AB]路", raw, re.IGNORECASE))
        and "物理隔断" in raw
    )


def _merge_shared_column_head_sections(results: list[CabinetResult]) -> list[CabinetResult]:
    grouped: dict[tuple[int, tuple[int, int, int, int]], list[CabinetResult]] = {}
    for result in results:
        if _is_column_head_section(result):
            grouped.setdefault((result.page_number, tuple(result.crop_box)), []).append(result)

    merged_away: set[str] = set()
    for group in grouped.values():
        if len(group) != 2:
            continue
        first = next((item for item in group if re.search(r"[AＡ]路", item.cabinet_name or "")), group[0])
        shared_items: list[BomItem] = []
        for result in group:
            retained_items: list[BomItem] = []
            for item in result.bom or []:
                name = item.material_name.casefold()
                if any(token in name for token in ("柜体", "机架", "双扇门", "底座", "物理隔断")):
                    shared_items.append(item)
                else:
                    retained_items.append(item)
            result.bom = retained_items
        if not shared_items:
            continue
        preferred = next((item for item in shared_items if "物理隔断" in item.material_name), None)
        structural = [item for item in shared_items if item is not preferred]
        keep: list[BomItem] = []
        for candidates in (
            [item for item in structural if any(token in item.material_name for token in ("柜体", "机架"))],
            [preferred] if preferred else [],
        ):
            if not candidates:
                continue
            item = max(candidates, key=lambda value: len(value.evidence or ""))
            item.cabinet_no = first.cabinet_no
            item.evidence = (
                f"{item.evidence}; 图纸将 A/B 路画在同一交流列头柜内，"
                "共享柜体结构/物理隔断仅计一次。"
            ).strip("; ")
            keep.append(item)
        first.bom = keep + (first.bom or [])
        first.cabinet_name = "交流列头柜（A/B路）"
        for result in group:
            if result is not first:
                merged_away.add(result.cabinet_no)
                for item in result.bom or []:
                    item.cabinet_no = first.cabinet_no
                    first.bom.append(item)
    return [result for result in results if result.cabinet_no not in merged_away]


def _cabinet_quantity_hints(project_input_context: str) -> dict[str, float]:
    hints: dict[str, float] = {}
    patterns = (
        r"([^|：:\r\n]{1,24}?(?:柜|屏|箱))\s*[×xX*]\s*(\d+(?:\.\d+)?)",
        r"([^|：:\r\n]{1,24}?(?:柜|屏|箱))\s*(?:数量|台数)\s*[：:]?\s*(\d+(?:\.\d+)?)",
    )
    for line in project_input_context.splitlines():
        for pattern in patterns:
            match = re.search(pattern, line)
            if not match:
                continue
            name = _normal_cabinet_name(match.group(1).strip(" -；;，,"))
            try:
                quantity = float(match.group(2))
            except ValueError:
                continue
            if name and 0 < quantity <= 10_000:
                hints[name] = quantity
    return hints


def _apply_project_quantity_hints(results: list[CabinetResult], project_input_context: str) -> None:
    hints = _cabinet_quantity_hints(project_input_context)
    for hint_name, target_total in hints.items():
        matched = [
            result for result in results
            if result.cabinet_name and (
                hint_name in _normal_cabinet_name(result.cabinet_name)
                or _normal_cabinet_name(result.cabinet_name) in hint_name
            )
        ]
        if not matched:
            continue
        factor = target_total / len(matched)
        if factor == 1:
            continue
        for result in matched:
            for item in result.bom or []:
                if isinstance(item.quantity, (int, float)) and item.quantity >= 0:
                    item.quantity = float(item.quantity) * factor
                item.needs_confirmation = True
                item.evidence = (
                    f"{item.evidence}; 项目输入明确 {hint_name} 总数量为 {target_total:g}，"
                    f"当前识别到{len(matched)}个同类柜实例，随柜材料按系数{factor:g}放大。"
                ).strip("; ")


def _process_one(
    crop: CabinetCrop,
    vision: CompatibleChatClient | None,
    text: CompatibleChatClient | None,
    offline: bool,
    output_dir: Path,
    project_input_context: str,
    cad_global_context: str,
    knowledge_base: KnowledgeBase | None,
) -> list[CabinetResult]:
    source_id = f"P{crop.page_number:02d}_{crop.cabinet_id}"
    cabinet_dir = output_dir / source_id
    cabinet_dir.mkdir(parents=True, exist_ok=True)
    image_path = cabinet_dir / "01_cabinet_crop.png"
    image_path.write_bytes(crop.image_path.read_bytes())
    result = CabinetResult("待确认柜号", None, crop.page_number, str(image_path), crop.box, crop.strategy, bom=[])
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
            .replace("{cad_global_context}", cad_global_context or "No confirmed CAD global auxiliary context.")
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
            item_no = _business_cabinet_no(payload.get("cabinet_no"))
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
                cabinet_quantity=float(payload["cabinet_quantity"]) if isinstance(payload.get("cabinet_quantity"), (int, float)) else None,
                cabinet_type=str(payload.get("cabinet_type") or "").strip() or None,
                cabinet_specification=str(payload.get("cabinet_specification") or "").strip() or None,
            )
            target_dir = cabinet_dir if len(payloads) == 1 else output_dir / f"{source_id}_{index:02d}"
            target_dir.mkdir(parents=True, exist_ok=True)
            if len(payloads) > 1:
                (target_dir / "01_cabinet_crop.png").write_bytes(image_path.read_bytes())
                (target_dir / "02_multimodal_raw_description.txt").write_text(raw, encoding="utf-8")
                (target_dir / "03_bom_prompt.txt").write_text(prompt, encoding="utf-8")
                if request_notes:
                    (target_dir / "04_text_bom_request_diagnostics.txt").write_text(
                        "；".join(request_notes), encoding="utf-8"
                    )
                (target_dir / "04_text_bom_response.txt").write_text(response, encoding="utf-8")
            (target_dir / "05_bom.json").write_text(
                json.dumps({
                    "cabinet_no": item_result.cabinet_no,
                    "cabinet_name": item_result.cabinet_name,
                    "cabinet_type": payload.get("cabinet_type") or None,
                    "cabinet_specification": payload.get("cabinet_specification") or None,
                    "cabinet_quantity": item_result.cabinet_quantity,
                    "items": [bom_item_to_component_dict(item) for item in item_result.bom or []],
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


def _load_cached_cabinet_result(output_dir: Path, crop: CabinetCrop) -> CabinetResult | None:
    source_id = f"P{crop.page_number:02d}_{crop.cabinet_id}"
    cabinet_dir = output_dir / source_id
    bom_path = cabinet_dir / "05_bom.json"
    manifest_path = cabinet_dir / "00_manifest.json"
    if not bom_path.is_file() or not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        payload = json.loads(bom_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(manifest, dict) or manifest.get("error"):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        return None
    cabinet_no = str(payload.get("cabinet_no") or manifest.get("cabinet_no") or "待确认柜号").strip()
    cabinet_name = payload.get("cabinet_name") or manifest.get("cabinet_name")
    item_payload = {
        "cabinet_name": cabinet_name,
        "cabinet_type": payload.get("cabinet_type") or manifest.get("cabinet_type"),
        "cabinet_specification": payload.get("cabinet_specification") or manifest.get("cabinet_specification"),
        "items": payload.get("items"),
    }
    return CabinetResult(
        cabinet_no=cabinet_no,
        cabinet_name=str(cabinet_name).strip() if cabinet_name else None,
        page_number=int(manifest.get("page_number") or crop.page_number),
        crop_path=str(manifest.get("crop_path") or cabinet_dir / "01_cabinet_crop.png"),
        crop_box=tuple(manifest.get("crop_box") or crop.box),
        strategy=str(manifest.get("strategy") or crop.strategy),
        raw_description=str(manifest.get("raw_description") or ""),
        bom=_items(cabinet_no, item_payload),
        cabinet_quantity=manifest.get("cabinet_quantity") or payload.get("cabinet_quantity"),
        cabinet_type=payload.get("cabinet_type") or manifest.get("cabinet_type"),
        cabinet_specification=payload.get("cabinet_specification") or manifest.get("cabinet_specification"),
    )


def process_cabinets(
    crops: list[CabinetCrop],
    vision: CompatibleChatClient | None,
    text: CompatibleChatClient | None,
    offline: bool,
    output_dir: Path,
    workers: int,
    project_input_context: str = "",
    knowledge_base: KnowledgeBase | None = None,
    cad_global_context: str = "",
) -> tuple[list[CabinetResult], list[BomItem], list[str]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[CabinetResult] = []
    pending_crops: list[CabinetCrop] = []
    for crop in crops:
        cached = _load_cached_cabinet_result(output_dir, crop)
        if cached is None:
            pending_crops.append(crop)
        else:
            results.append(cached)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(
            _process_one, crop, vision, text, offline, output_dir,
            project_input_context, cad_global_context, knowledge_base,
        ) for crop in pending_crops]
        for future in as_completed(futures):
            results.extend(future.result())
    results.sort(key=lambda item: item.cabinet_no)
    results = _merge_shared_column_head_sections(results)
    _apply_project_quantity_hints(results, project_input_context)
    items = [bom for result in results for bom in (result.bom or [])]
    errors = [f"{result.cabinet_no}: {result.error}" for result in results if result.error]
    (output_dir / "cabinet_results.json").write_text(
        json.dumps([asdict(result) for result in results], ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return results, items, errors
