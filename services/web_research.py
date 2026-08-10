from __future__ import annotations

import json
import re
from typing import Any

from core.models import BomItem
from services.llm_client import CompatibleChatClient, LlmError, extract_json
from services.serper_client import SerperClient, SerperError


RESEARCH_PLAN_PROMPT = """
你是低压配电柜选型研究员。请从待确认 BOM 中挑出确实值得联网核验的主元件，
并为每个元件生成最多两个中文搜索词。不要为线槽、扎带、标签等低价值通用辅材搜索。
只输出合法 JSON，不要输出 Markdown：
{"items":[{"item_id":"","reason":"","queries":[""]}]}

只允许研究这些情况：缺少品牌/型号、型号参数不完整、或价格影响较大的主元件。
项目输入和图纸事实优先，不能通过搜索结果覆盖已有明确字段。

项目输入：
{project_input}

待确认 BOM：
{items}
""".strip()

RESEARCH_REVIEW_PROMPT = """
你是低压成套设备工程师。请根据 BOM 项、搜索结果和项目输入，提取可以被来源直接支持的候选品牌/型号/参数/价格。
不要把搜索摘要中的猜测当成事实；没有明确来源就填 null。
只输出合法 JSON，不要输出 Markdown：
{"items":[{"item_id":"","brand":null,"model":null,"unit_price":null,
 "currency":"CNY","confidence":0.0,"source_url":null,"evidence":"","price_note":"",
 "recommendation":"","needs_confirmation":true}]}

规则：
1. 不覆盖项目输入或图纸已经明确的品牌、型号、规格。
2. 只接受搜索结果中出现的型号；source_url 必须来自提供的结果。
3. unit_price 只能填写明确的公开价格或购物结果价格，无法确认则为 null。
4. 网络价格统一标记为待人工确认，置信度不超过 0.65。
5. 没有可靠候选时全部填 null，并说明原因。

项目输入：
{project_input}

待研究 BOM：
{items}

搜索结果：
{search_results}
""".strip()


def _high_value(item: BomItem) -> bool:
    text = re.sub(r"[\s_\-/\\,，。:：()（）]+", "", f"{item.material_name} {item.specification or ''}".casefold())
    keywords = (
        "断路器", "塑壳", "框架", "mccb", "acb", "ats", "双电源", "防雷",
        "浪涌", "spd", "电表", "多功能表", "电流互感器", "ct", "接触器",
        "隔离开关", "熔断器", "变频器", "控制器", "软启动器",
    )
    return any(keyword in text for keyword in keywords)


class WebResearchService:
    def __init__(
        self,
        client: SerperClient,
        text_model: CompatibleChatClient | None,
        max_items: int = 8,
        offline: bool = False,
    ) -> None:
        self.client = client
        self.text_model = text_model
        self.max_items = max(0, max_items)
        self.offline = offline

    def run(self, items: list[BomItem], project_input: str) -> tuple[list[BomItem], dict[str, Any], list[str]]:
        trace: dict[str, Any] = {"enabled": self.client.enabled, "plans": [], "searches": [], "reviews": []}
        errors: list[str] = []
        if self.offline or not self.client.enabled or not self.text_model or not self.max_items:
            trace["skipped_reason"] = (
                "离线模式已启用" if self.offline
                else "未配置 SERPER_API_KEY" if not self.client.enabled
                else "文本模型未配置" if not self.text_model
                else "WEB_RESEARCH_MAX_ITEMS=0"
            )
            return items, trace, errors
        candidates = [
            item for item in items
            if item.needs_confirmation and _high_value(item)
            and (not item.brand or not item.specification or item.unit_price is None)
        ][: self.max_items]
        if not candidates:
            trace["skipped_reason"] = "没有需要联网核验的高价值待确认项"
            return items, trace, errors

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
        try:
            plan_response = self.text_model.chat([{
                "role": "user",
                "content": RESEARCH_PLAN_PROMPT.replace("{project_input}", project_input[:24000])
                .replace("{items}", json.dumps(payload, ensure_ascii=False)),
            }])
            plan = extract_json(plan_response)
            trace["plan_response"] = plan_response
        except LlmError as exc:
            errors.append(f"网络检索规划失败: {exc}")
            return items, trace, errors

        by_id = {item.item_id: item for item in candidates}
        search_results: list[dict[str, Any]] = []
        fetched_at_by_item: dict[str, str] = {}
        allowed_urls_by_item: dict[str, set[str]] = {}
        for row in plan.get("items", []):
            if not isinstance(row, dict) or str(row.get("item_id")) not in by_id:
                continue
            queries = [str(query).strip() for query in row.get("queries", []) if str(query).strip()][:2]
            trace["plans"].append({"item_id": row["item_id"], "reason": row.get("reason"), "queries": queries})
            for query in queries:
                try:
                    result = self.client.search(query)
                    search_results.append({"item_id": row["item_id"], **result})
                    fetched_at_by_item[str(row["item_id"])] = str(result.get("fetched_at") or "")
                    allowed_urls_by_item.setdefault(str(row["item_id"]), set()).update(
                        str(entry.get("link"))
                        for entry in (result.get("organic") or []) + (result.get("shopping") or [])
                        if isinstance(entry, dict) and entry.get("link")
                    )
                    trace["searches"].append({"item_id": row["item_id"], "query": query, "result": result})
                except SerperError as exc:
                    errors.append(f"Serper 搜索失败（{query}）: {exc}")

        if not search_results:
            return items, trace, errors
        compact_results = []
        for result in search_results:
            compact_results.append({
                "item_id": result["item_id"],
                "query": result["query"],
                "organic": result.get("organic", [])[:5],
                "shopping": result.get("shopping", [])[:5],
            })
        try:
            review_response = self.text_model.chat([{
                "role": "user",
                "content": RESEARCH_REVIEW_PROMPT.replace("{project_input}", project_input[:24000])
                .replace("{items}", json.dumps(payload, ensure_ascii=False))
                .replace("{search_results}", json.dumps(compact_results, ensure_ascii=False)),
            }])
            review = extract_json(review_response)
            trace["review_response"] = review_response
        except LlmError as exc:
            errors.append(f"网络检索分析失败: {exc}")
            return items, trace, errors

        queries_by_item = {
            str(plan_row.get("item_id")): plan_row.get("queries") or []
            for plan_row in trace["plans"] if isinstance(plan_row, dict)
        }
        for row in review.get("items", []):
            if not isinstance(row, dict):
                continue
            item = by_id.get(str(row.get("item_id")))
            if not item:
                continue
            source_url = str(row.get("source_url") or "").strip()
            try:
                confidence = min(max(float(row.get("confidence", 0) or 0), 0.0), 0.65)
            except (TypeError, ValueError):
                confidence = 0.0
            model = str(row.get("model") or "").strip()
            brand = str(row.get("brand") or "").strip()
            price = row.get("unit_price")
            input_specification = item.specification
            if not source_url or source_url not in allowed_urls_by_item.get(item.item_id, set()) or confidence < 0.45:
                continue
            selection_changed = False
            if not item.brand and brand:
                item.brand = brand
                selection_changed = True
            if not item.specification and model:
                item.specification = model
                selection_changed = True
            if price is not None and isinstance(price, (int, float)) and 0 <= float(price) <= 10_000_000:
                item.unit_price = float(price)
                item.amount = item.unit_price * item.quantity if isinstance(item.quantity, (int, float)) else None
                item.price_type = "web_observation"
                item.price_source = source_url
                item.price_confidence = confidence
                item.price_observed_at = fetched_at_by_item.get(item.item_id) or None
            # A price lookup must not erase the authoritative source of an
            # existing brand/model selection.  Mark only fields actually
            # supplemented by the online candidate as web-researched.
            if selection_changed:
                item.selection_source = "web_research"
            item.needs_confirmation = True
            item.evidence = (
                f"{item.evidence}; 网络检索候选: {brand or '未确定'} {model or '未确定'}"
                f"; 来源: {source_url}; {row.get('evidence') or row.get('recommendation') or ''}"
            ).strip("; ")
            # This compact, source-validated record is archived separately
            # from the run trace for later human review/promotion into the
            # local knowledge base.  It does not become a runtime default.
            archived_row = dict(row)
            archived_row.update({
                "material_name": item.material_name,
                "input_specification": input_specification,
                "applied_specification": item.specification,
                "unit": item.unit,
                "fetched_at": fetched_at_by_item.get(item.item_id) or None,
                "queries": queries_by_item.get(item.item_id, []),
            })
            trace["reviews"].append(archived_row)
            trace.setdefault("reviewed_candidates", []).append(archived_row)
        return items, trace, errors
