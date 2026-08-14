from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from core.models import BomItem, bom_item_to_bom_dict
from services.llm_client import CompatibleChatClient, LlmError


class CadBomConstraintError(ValueError):
    pass


CAD_BOM_CONSTRAINT_PROMPT = """
你是低压电气成套设备BOM 审核工程师。

输入包括：
1. CAD经过分割后的电柜图片经过多模态模型生成的柜体物料BOM；
2. 从CAD图纸中的所有文字信息提取出来的全局报价辅助信息，里面可能会包元器件信息、数量，规格、品牌、要求等。
请用全局辅助信息对柜体物料BOM 做查缺补漏，输出最终 CAD 来源 BOM。必须遵守：

1. 最终 items 只输出融合 BOM 字段：item_id、cabinet_no、cabinet_name、cabinet_type、cabinet_specification、material_name、specification、unit、quantity、brand，以及可选 evidence。
2. 全局说明是 CAD 来源内部约束，不是让你重新生成整个项目 BOM。
3. 明确写有“新增、采购、增加、更换为、替换为”的设备或材料，可以补充为 BOM 项。
4. 仅将新增或替换后的设备计入采购 BOM。
5. “利旧、甲供、不在本次范围、不报价”的内容不得作为新增采购项；必要时应移除图像 BOM 中对应项目。
6. 如果图像 BOM 已识别出同一设备，可用全局说明补充或修正数量、规格、型号、品牌和柜号，但必须在 evidence 中同时保留图像证据和全局说明证据。
7. 项目总数量不能错误复制到每个柜体；不能确定作用范围时保持原项。
8. 不得根据行业常识编造辅材、型号、数量或品牌。本阶段不处理产品 ID、单价、金额或任何报价字段。
9. cabinet_no 必须是图中真实柜号；不得使用图片文件名、Region ID 或 Pxx_auto_xx 等内部编号。无法确定时使用 待确认柜号。
10. 柜号、柜名、柜型和柜体规格是不同字段，不能相互替代；没有明确依据时柜名、柜型、柜体规格为 null。
11. conflicts 记录无法自动解决的数量、型号、动作和范围冲突；decisions 记录补充、修正、保留或排除原因。

只输出合法 JSON，不要 Markdown：
{
  "items": [{
    "item_id": "",
    "cabinet_no": "",
    "cabinet_name": null,
    "cabinet_type": null,
    "cabinet_specification": null,
    "material_name": "",
    "specification": null,
    "unit": "项",
    "quantity": null,
    "brand": null,
    "evidence": ""
  }],
  "conflicts": [{"subject": "", "reason": "", "evidence": "", "needs_confirmation": true}],
  "decisions": [{"subject": "", "action": "add|update|keep|exclude", "reason": ""}]
}

CAD 全局报价约束说明：
{cad_context}

CAD Region 图像 BOM：
{visual_bom}
""".strip()


class CadBomConstraintService:
    """Apply readable CAD summary constraints to visual Region BomItem records."""

    def apply(
        self,
        client: CompatibleChatClient,
        visual_items: list[BomItem],
        cad_context: str,
        output_dir: Path,
    ) -> tuple[list[BomItem], list[dict[str, Any]], list[dict[str, Any]]]:
        prompt = CAD_BOM_CONSTRAINT_PROMPT.replace(
            "{cad_context}", cad_context.strip() or "无明确事实"
        ).replace(
            "{visual_bom}", json.dumps([bom_item_to_bom_dict(item) for item in visual_items], ensure_ascii=False)
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "cad_bom_constraint_prompt.txt").write_text(prompt, encoding="utf-8")
        response, payload = client.chat_json([{"role": "user", "content": prompt}])
        (output_dir / "cad_bom_constraint_response.txt").write_text(response, encoding="utf-8")
        items = self._items(payload.get("items"))
        conflicts = self._dict_list(payload.get("conflicts"))
        decisions = self._dict_list(payload.get("decisions"))
        return items, conflicts, decisions

    @staticmethod
    def _items(rows: Any) -> list[BomItem]:
        if not isinstance(rows, list):
            return []
        items: list[BomItem] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            material_name = str(row.get("material_name") or "").strip()
            if not material_name:
                continue
            source_type = str(row.get("source_type") or "drawing_direct")
            if source_type not in {"drawing_direct", "rule_inferred"}:
                source_type = "rule_inferred"
            selection_source = str(row.get("selection_source") or "drawing")
            if selection_source not in {"input", "drawing", "model", "database"}:
                selection_source = "drawing"
            confidence = CadBomConstraintService._optional_float(row.get("confidence")) or 0.0
            items.append(BomItem(
                item_id=str(row.get("item_id") or uuid.uuid4().hex[:10]),
                cabinet_no=str(row.get("cabinet_no") or "CAD全局待定位"),
                material_name=material_name,
                cabinet_name=CadBomConstraintService._optional_text(row.get("cabinet_name")),
                cabinet_type=CadBomConstraintService._optional_text(row.get("cabinet_type")),
                cabinet_specification=CadBomConstraintService._optional_text(row.get("cabinet_specification")),
                specification=CadBomConstraintService._optional_text(row.get("specification")),
                unit=str(row.get("unit") or "项"),
                quantity=CadBomConstraintService._optional_float(row.get("quantity")),
                brand=CadBomConstraintService._optional_text(row.get("brand")),
                source_type=source_type,
                evidence=str(row.get("evidence") or ""),
                confidence=max(0.0, min(confidence, 1.0)),
                needs_confirmation=bool(row.get("needs_confirmation", True)),
                selection_source=selection_source,
            ))
        return items

    @staticmethod
    def _dict_list(value: Any) -> list[dict[str, Any]]:
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    @staticmethod
    def _optional_text(value: Any) -> str | None:
        text = str(value or "").strip()
        return text or None

    @staticmethod
    def _optional_float(value: Any) -> float | None:
        if value in {None, ""}:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
