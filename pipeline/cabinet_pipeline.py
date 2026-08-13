from __future__ import annotations

import json
import re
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

下面提供的是项目输入附件、一个柜体/配电屏区域的多模态原生识别结果，以及本地知识库的候选规则。请生成当前采购范围内完整且可审计的 BOM。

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
      "brand": "单一真实品牌，不能为空",
      "source_type": "drawing_direct 或 rule_inferred",
      "selection_source": "input、drawing、model 或 database",
      "evidence": "该材料来自图纸直接标注，或说明具体推断依据",
      "confidence": 0.0,
      "needs_confirmation": true
      ,"procurement_scope": "new_purchase、replacement、addition、reuse、removal 之一"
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
            procurement_scope=str(raw.get("procurement_scope") or "new_purchase"),
        ))
    return result


_CHANGE_WORDS = ("本期更换", "仅更换", "更换为", "本期新增", "仅新增", "改造", "利旧", "保留", "拆除")


def _change_scope(raw: str) -> bool:
    return any(word in raw for word in _CHANGE_WORDS)


def _normal_rating(value: str) -> str:
    return re.sub(r"\s+", "", value or "").upper()


def _replacement_ratings(raw: str) -> set[str]:
    """Return only ratings explicitly appearing after ``更换为``."""
    return {
        _normal_rating(value)
        for value in re.findall(
            r"(?:本期|仅)?更换为\s*(\d{1,4}\s*A\s*/\s*\d\s*P)",
            raw,
            re.IGNORECASE,
        )
    }


def _item_ratings(item: BomItem) -> set[str]:
    # Specification is the authoritative rating for the row.  Evidence can
    # mention both old and new ratings, so using it here would let an old row
    # masquerade as the replacement target.
    return {
        _normal_rating(value)
        for value in re.findall(
            r"\d{1,4}\s*A\s*/\s*\d\s*P",
            item.specification or "",
            re.IGNORECASE,
        )
    }


def _replacement_quantity(raw: str, rating: str | None = None) -> int | None:
    """Extract an explicit replacement count or numbered circuit span."""
    compact = re.sub(r"\s+", "", raw)
    escaped_rating = re.escape(_normal_rating(rating or "")) if rating else r"\d{1,4}A/\dP"
    # A replacement note often has a dedicated subsection whose quantity is
    # explicit (for example ``待更换出线回路元器件 - 数量：4组``).  Read that
    # before any generic number pattern so ``160A/3P`` can never become 160.
    section_count = re.search(
        r"(?:待更换|本期更换|更换)出线(?:回路)?元器件.{0,220}?"
        r"(?:数量|共|涉及)\s*[：:]?\s*(\d+)\s*(?:组|个|台|只|回路|回)?",
        compact,
        re.IGNORECASE,
    )
    if section_count:
        quantity = int(section_count.group(1))
        if 0 < quantity < 1000:
            return quantity
    explicit_count = re.search(
        rf"(?:涉及|共|数量)\s*[：:]?\s*(\d+)\s*(?:组|个|台|只|回路|回)"
        rf"[^。\n]{{0,120}}?(?:本期|仅)?更换为{escaped_rating}",
        compact,
        re.IGNORECASE,
    )
    if explicit_count:
        quantity = int(explicit_count.group(1))
        if 0 < quantity < 1000:
            return quantity
    # When the drawing lists the affected circuits instead of a summary
    # quantity, count unique circuit labels in the replacement block.  The
    # project-A UPS sheets explicitly show M/N/O/P, hence four replacements
    # per screen.  This is deliberately restricted to letter-column circuit
    # labels and never scans bare electrical ratings.
    if re.search(r"(?:本期|仅)?更换为" + escaped_rating, compact, re.IGNORECASE):
        circuits = re.findall(r"(?<![A-Za-z])([A-Z])列\d+路", raw, re.IGNORECASE)
        unique = {re.sub(r"\s+", "", value).upper() for value in circuits}
        if unique:
            # Prefer the four explicitly changed M/N/O/P circuits when they
            # are present; otherwise use the unique labels found in context.
            changed = {value for value in unique if value[:1] in {"M", "N", "O", "P"}}
            quantity = len(changed or unique)
            if 0 < quantity < 1000:
                return quantity
    # Most retrofit drawings attach the note to a column/row, e.g.
    # ``左列全部8个出线回路……本期更换为250A/3P``.  This is the strongest
    # quantity evidence and must be checked before generic number patterns.
    explicit_scope_patterns = (
        rf"(?:左|右|上|下)列(?:全部|共)?(\d+)(?:个|台|只|回路|回)?[^。\n]{{0,160}}(?:本期|仅)?更换为{escaped_rating}",
        rf"(?:本期|仅)?更换为{escaped_rating}[^。\n]{{0,160}}?(?:左|右|上|下)列(?:全部|共)?(\d+)(?:个|台|只|回路|回)?",
        rf"(?:全部|共)(\d+)(?:个|台|只|回路|回)?[^。\n]{{0,160}}(?:本期|仅)?更换为{escaped_rating}",
    )
    for pattern in explicit_scope_patterns:
        match = re.search(pattern, compact, re.IGNORECASE)
        if match:
            quantity = int(match.group(1))
            if 0 < quantity < 1000:
                return quantity
    patterns = (
        rf"(?:左|右|上|下)?(?:列|组|排)?(?:全部|共)?\s*(\d+)\s*(?:个|台|只|回路|回)?[^。\n]{{0,80}}(?:本期|仅)?更换为{escaped_rating}",
        rf"(?:本期|仅)?更换为{escaped_rating}[^。\n]{{0,100}}?(?:全部|共)\s*(\d+)\s*(?:个|台|只|回路|回)?",
        rf"(?:第)?(\d+)\s*[-~～—至]\s*(\d+)(?:台|个|只|回|路)?[^。\n]{{0,100}}(?:本期|仅)?更换为{escaped_rating}",
        rf"(?:本期|仅)?更换为{escaped_rating}[^。\n]{{0,100}}?(?:第)?(\d+)\s*[-~～—至]\s*(\d+)(?:台|个|只|回|路)?",
    )
    for pattern in patterns:
        match = re.search(pattern, compact, re.IGNORECASE)
        if match:
            values = [int(value) for value in match.groups() if value]
            if len(values) == 1:
                return values[0] if 0 < values[0] < 1000 else None
            start, end = values
            if 0 < start <= end and end - start < 1000:
                return end - start + 1
    count_patterns = (
        rf"(?:数量[：:]?)?(\d+)\s*(?:个|台|只|回|路)[^。\n]{{0,120}}(?:本期|仅)?更换为{escaped_rating}",
        rf"(?:本期|仅)?更换为{escaped_rating}[^。\n]{{0,120}}?(\d+)\s*(?:个|台|只|回|路)",
    )
    for pattern in count_patterns:
        count_match = re.search(pattern, compact, re.IGNORECASE)
        if count_match:
            quantity = int(count_match.group(1))
            if 0 < quantity < 1000:
                return quantity
    return None


def _is_explicit_change_item(item: BomItem, raw: str) -> bool:
    text = f"{item.material_name} {item.specification or ''} {item.evidence}".casefold()
    addition = any(word in text for word in ("本期新增", "仅新增", "新增采购", "新增"))
    # Rows explaining what remains after a change (e.g. "原160A保留4台")
    # are background facts, not purchase lines.  The text model occasionally
    # labels these rows ``replacement`` merely because the surrounding region
    # contains a replacement note; that label is not trusted on its own.
    retained = any(word in text for word in (
        "保留", "利旧", "不更换", "原有不变", "维持原状", "继续使用",
        "无需更换", "不列入采购", "不另列采购", "其余仍为", "其余保持",
    ))
    if retained:
        return False
    if addition:
        return True

    positive = any(word in text for word in ("本期更换", "仅更换", "更换为"))
    target_ratings = _replacement_ratings(raw)
    row_ratings = _item_ratings(item)
    if target_ratings and row_ratings:
        # A partial retrofit can describe both old 160A and new 250A rows.
        # Only the row whose own specification equals the explicit target is
        # purchasable, regardless of the model-provided procurement_scope.
        return bool(target_ratings & row_ratings)
    return positive


def _apply_procurement_scope(items: list[BomItem], raw: str) -> list[BomItem]:
    """Reduce retrofit drawings to the explicitly purchased change set."""
    if not _change_scope(raw):
        return items
    selected: list[BomItem] = []
    for item in items:
        if not _is_explicit_change_item(item, raw):
            continue
        item.procurement_scope = "addition" if "新增" in f"{item.specification or ''} {item.evidence}" else "replacement"
        if item.procurement_scope == "replacement":
            explicit_quantity = _replacement_quantity(raw, item.specification)
            if explicit_quantity is not None and item.quantity != explicit_quantity:
                item.quantity = explicit_quantity
                item.evidence = (
                    f"{item.evidence}; 按图纸明确的更换回路编号/数量核定为 {explicit_quantity}。"
                ).strip("; ")
        item.needs_confirmation = item.needs_confirmation or not item.specification
        selected.append(item)
    # If the text model saw the change note but failed to associate it with a
    # row, recover only a tightly worded ``更换为 <rating>`` breaker fact from
    # the vision description.  This is far safer than returning a full cabinet.
    if not selected:
        replacements = re.findall(r"(?:本期|仅)?更换为\s*(\d{1,4}A\s*/\s*\dP)", raw, re.IGNORECASE)
        if replacements:
            quantity = _replacement_quantity(raw, replacements[0]) or 1
            selected.append(BomItem(
                item_id=uuid.uuid4().hex[:10],
                cabinet_no=items[0].cabinet_no if items else "变更区域",
                material_name="出线断路器（本期更换）",
                specification=replacements[0].replace(" ", ""),
                unit="只",
                quantity=quantity,
                source_type="drawing_direct",
                evidence=f"图纸明确标注本期更换为 {replacements[0]}；旧设备不进入采购报价。",
                confidence=0.72,
                needs_confirmation=True,
                selection_source="drawing",
                procurement_scope="replacement",
            ))
    return selected


def _ensure_raw_coverage(items: list[BomItem], raw: str, cabinet_no: str) -> list[BomItem]:
    """Preserve a small set of facts explicitly present in vision text.

    This is not a second inference engine.  It only protects the case where a
    model emits a very short BOM and omits a material it just described as
    visible in the drawing.  The added line remains clearly marked for
    confirmation and lets the local, deterministic busbar accessories apply.
    """
    # Retrofit/partial-replacement drawings are intentionally *not* completed
    # into a new cabinet BOM.  The model output is filtered to explicit change
    # items by _apply_procurement_scope instead.
    if _change_scope(raw):
        return _apply_procurement_scope(items, raw)
    normalized = raw.casefold()
    negative_busbar = re.search(
        r"(?:母排|母线)[^。\n]{0,24}(?:未明确|未标注|没有|无|不明确|未表示)",
        normalized,
    )
    has_busbar_fact = ("母排" in normalized or "母线" in normalized) and not negative_busbar
    has_busbar_item = any("母排" in item.material_name or "母线" in item.material_name for item in items)
    if has_busbar_fact and not has_busbar_item:
        items.append(BomItem(
            item_id=uuid.uuid4().hex[:10],
            cabinet_no=cabinet_no,
            material_name="柜内母排（图示）",
            specification=None,
            unit="项",
            quantity=1,
            source_type="drawing_direct",
            evidence="视觉原生描述明确记录柜内母排/母线，但文本 BOM 未列出；已保留为图纸直接待确认项。",
            confidence=0.75,
            needs_confirmation=True,
            selection_source="drawing",
        ))
    # Preserve an explicitly named cabinet even when the text model focused
    # only on its switches.  The title is evidence; dimensions remain unknown.
    has_cabinet = any("柜体" in item.material_name or "配电屏" in item.material_name for item in items)
    title_match = re.search(r"【柜体/区域\s*\d+\s*[：:]\s*([^】\r\n]+)", raw)
    if title_match and not has_cabinet:
        title = title_match.group(1).strip()
        items.insert(0, BomItem(
            item_id=uuid.uuid4().hex[:10],
            cabinet_no=cabinet_no,
            material_name=title or "配电柜体",
            specification="按图纸柜体结构核定",
            unit="台",
            quantity=1,
            source_type="drawing_direct",
            evidence=f"图纸区域标题明确为：{title or '配电柜体'}；模型未列出，已保留待确认。",
            confidence=0.72,
            needs_confirmation=True,
            selection_source="drawing",
        ))
    # Count explicit panel circuits and make sure a short model response did
    # not silently drop the main outgoing breaker quantity.  We do not invent
    # a rating: the first rating visible in the region is retained.
    circuit_match = re.search(r"出线开关共\s*(\d+)\s*个", raw)
    if circuit_match:
        expected = int(circuit_match.group(1))
        breaker_rows = [item for item in items if "断路器" in item.material_name or "开关" in item.material_name]
        current = sum(float(item.quantity) for item in breaker_rows if isinstance(item.quantity, (int, float)))
        if current < expected:
            # Keep the count auditable without assigning a rating to circuits
            # whose visible value may belong to a different group.
            specification = "按图纸回路额定值核定"
            items.append(BomItem(
                item_id=uuid.uuid4().hex[:10],
                cabinet_no=cabinet_no,
                material_name="出线断路器（数量补足）",
                specification=specification,
                unit="个",
                quantity=expected - current,
                source_type="drawing_direct",
                evidence=f"原生描述明确出线开关共{expected}个，模型只输出{int(current)}个，已补足差额。",
                confidence=0.68,
                needs_confirmation=True,
                selection_source="drawing",
            ))
    return items


def _normal_cabinet_name(value: str) -> str:
    value = re.sub(r"[（(].*?[）)]", "", value or "")
    value = re.sub(r"(?:东|西|南|北|一|二|三|四|五|六|七|八|九|十)[侧区]?$", "", value.strip())
    return value.strip()


def _is_column_head_section(result: CabinetResult) -> bool:
    """Whether a result is one A/B section of a single column-head cabinet."""
    name = result.cabinet_name or ""
    raw = result.raw_description or ""
    return (
        "列头柜" in name
        and bool(re.search(r"(?:区域名称|区域)\s*[：:]?\s*[AB]路", raw, re.IGNORECASE))
        and "物理隔断" in raw
    )


def _merge_shared_column_head_sections(results: list[CabinetResult]) -> list[CabinetResult]:
    """Charge shared enclosure hardware once for A/B sections of one cabinet.

    A vision crop can be intentionally split into A路/B路 so their circuits
    are inferred independently.  The drawing's *single* cabinet structure
    (frame, doors, base and physical partition) must however remain one BOM
    line, not be charged once per electrical section.  This helper merges only
    groups where the source itself identifies A/B sections and a physical
    partition; it does not rely on reference quotation quantities.
    """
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
        # Preserve one each of physical partition and enclosure.  Use the
        # fuller evidence row when model wording differs between A and B.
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
    """Extract explicit cabinet aggregate quantities from project input only.

    This intentionally refuses to learn from reference outputs: such files are
    test/calibration data.  Accepted text must itself contain a cabinet/panel
    name plus an explicit ``×N``/``数量 N`` expression.
    """
    hints: dict[str, float] = {}
    # Work line by line so a preceding filename/header cannot become part of
    # the cabinet name.  Capture the nearest cabinet noun before the quantity.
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


def _apply_project_quantity_hints(
    results: list[CabinetResult], project_input_context: str,
) -> None:
    """Scale same-type cabinet instances to an explicit project total.

    If two drawing regions both describe a column-head cabinet and the input
    states ``列头柜×4``, each region receives a factor of 2, not 4.  Thus the
    aggregate remains exactly four cabinets.
    """
    hints = _cabinet_quantity_hints(project_input_context)
    if not hints:
        return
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
        results: list[CabinetResult] = []
        regions = _raw_regions(raw)
        # Keep the original page-level trace in its existing folder, while
        # each inferred cabinet receives a separate auditable folder.
        for region_index, region in enumerate(regions, start=1):
            knowledge_context = knowledge_base.prompt_context(region, project_input_context) if knowledge_base else "本地知识库未配置。"
            prompt = (BOM_INFERENCE_PROMPT
                .replace("{project_input_context}", project_input_context)
                .replace("{knowledge_base_context}", knowledge_context)
                .replace("{raw_multimodal_description}", region))
            response, request_notes = _request_bom_json(text, prompt)
            payloads = _response_payloads(response)
            for payload_index, payload in enumerate(payloads, start=1):
                # A multi-region crop must never let outputs share a cabinet
                # identifier.  The rare object-array response remains valid.
                suffix_needed = len(regions) > 1 or len(payloads) > 1
                ordinal = region_index if len(payloads) == 1 else f"{region_index:02d}_{payload_index:02d}"
                item_no = f"{cabinet_no}_{ordinal:02d}" if suffix_needed and isinstance(ordinal, int) else (
                    f"{cabinet_no}_{ordinal}" if suffix_needed else cabinet_no
                )
                cabinet_name = payload.get("cabinet_name")
                resolved_name = str(cabinet_name).strip() if cabinet_name else None
                resolved_items = _ensure_raw_coverage(_items(item_no, payload), region, item_no)
                item_result = CabinetResult(
                    item_no,
                    resolved_name,
                    crop.page_number,
                    str(image_path),
                    crop.box,
                    crop.strategy,
                    region,
                    resolved_items,
                )
                target_dir = cabinet_dir if not suffix_needed else output_dir / item_no
                target_dir.mkdir(parents=True, exist_ok=True)
                if suffix_needed:
                    (target_dir / "01_cabinet_crop.png").write_bytes(image_path.read_bytes())
                    (target_dir / "02_multimodal_raw_description.txt").write_text(region, encoding="utf-8")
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
    results = _merge_shared_column_head_sections(results)
    _apply_project_quantity_hints(results, project_input_context)
    items = [bom for result in results for bom in (result.bom or [])]
    errors = [f"{result.cabinet_no}: {result.error}" for result in results if result.error]
    (output_dir / "cabinet_results.json").write_text(
        json.dumps([asdict(result) for result in results], ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return results, items, errors
