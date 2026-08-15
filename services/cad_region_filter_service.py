from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from services.llm_client import CompatibleChatClient, LlmError
from services.cad_region_service import decode_cad_text


class CadRegionFilterError(ValueError):
    pass


class CadRegionFilterService:
    """Keep only LLM-selected low-voltage cabinet Regions for CAD BOM processing."""

    def __init__(self, root: Path, text_client_factory=None) -> None:
        self.root = root.resolve()
        self.output_root = self.root / ".huigongyun_data" / "project_runs"
        self.text_client_factory = text_client_factory

    def filter(self, payload: dict[str, Any]) -> dict[str, Any]:
        project = str(payload.get("project") or "").strip()
        run_id = str(payload.get("runId") or "").strip()
        strategy = str(payload.get("strategy") or "llm").strip().lower()
        if strategy != "llm":
            raise CadRegionFilterError("当前仅支持 LLM Region 筛选")

        summary = self._load_summary(project, run_id, payload.get("summary"))
        images = summary.get("images")
        if not isinstance(images, list):
            raise CadRegionFilterError("summary.images 必须是数组")
        normalized = [item for item in (self._normalize_image(image) for image in images) if item]
        client = self.text_client_factory() if self.text_client_factory else None
        if client is None:
            raise CadRegionFilterError("未配置文本模型，无法执行 LLM Region 筛选")

        llm_result = self._llm(client, normalized)
        selected = llm_result["selected"]
        result = {
            "project": project,
            "runId": run_id or summary.get("runId"),
            "strategy": "llm",
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "sourceSummary": str(payload.get("summaryPath") or self._summary_path(project, run_id)),
            "selected": selected,
            "selectedImageIds": [item["imageId"] for item in selected],
            "count": len(selected),
        }
        output_path = self._output_path(project, run_id)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        output_path.with_name("region_prefilter_llm_prompt.txt").write_text(
            llm_result["prompt"], encoding="utf-8"
        )
        output_path.with_name("region_prefilter_llm_response.txt").write_text(
            llm_result["rawResponse"], encoding="utf-8"
        )
        result["outputPath"] = str(output_path)
        return result

    def _load_summary(self, project: str, run_id: str, inline: Any) -> dict[str, Any]:
        if isinstance(inline, dict):
            return inline
        path = self._summary_path(project, run_id)
        if not path.is_file():
            raise CadRegionFilterError(f"未找到 run_summary.json：{path}")
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CadRegionFilterError(f"读取 run_summary.json 失败：{exc}") from exc
        if not isinstance(value, dict):
            raise CadRegionFilterError("run_summary.json 顶层必须是对象")
        return value

    def _summary_path(self, project: str, run_id: str) -> Path:
        if not project or not run_id:
            raise CadRegionFilterError("project 和 runId 不能为空")
        project_root = self.output_root / self._safe_name(project)
        candidates = (
            project_root / self._safe_name(run_id) / "cad-run" / "run_summary.json",
            project_root / "cad_runs" / self._safe_name(run_id) / "run_summary.json",
            project_root / "audit_runs" / self._safe_name(run_id) / "cad-run" / "run_summary.json",
        )
        return next((path for path in candidates if path.is_file()), candidates[0])

    def _output_path(self, project: str, run_id: str) -> Path:
        return self._summary_path(project, run_id).with_name("region_prefilter_llm.json")

    @staticmethod
    def _normalize_image(image: Any) -> dict[str, Any] | None:
        if not isinstance(image, dict) or not str(image.get("imageId") or "").strip():
            return None
        raw_text = image.get("text")
        if isinstance(raw_text, list):
            text = [
                decoded
                for value in raw_text
                if (decoded := decode_cad_text(value).strip())
            ]
        else:
            decoded = decode_cad_text(raw_text).strip()
            text = [decoded] if decoded else []
        try:
            relevance = float(image.get("quoteRelevance", 0.0) or 0.0)
        except (TypeError, ValueError):
            relevance = 0.0
        return {
            "imageId": str(image["imageId"]).strip(),
            "text": text,
            "quoteRelevance": min(1.0, max(0.0, relevance)),
            "imageFile": image.get("imageFile"),
        }

    @staticmethod
    def _llm(client: CompatibleChatClient, images: list[dict[str, Any]]) -> dict[str, Any]:
        prompt = CadRegionFilterService._build_prompt(images)
        try:
            raw_response, raw = client.chat_json([{"role": "user", "content": prompt}])
        except (LlmError, ValueError, TypeError) as exc:
            raise CadRegionFilterError(f"LLM Region 筛选失败：{exc}") from exc
        result = CadRegionFilterService._normalize_llm_result(raw, images)
        result["prompt"] = prompt
        result["rawResponse"] = raw_response
        return result

    @staticmethod
    def _build_prompt(images: list[dict[str, Any]]) -> str:
        return (
            '''# 角色
            你是一名电气工程图纸分类专家，擅长从大量混杂的工程图纸中精准识别【低压成套电气柜】相关图纸。
            # 任务
            分析给定的 run_summary.json 文件，从中筛选出所有描述【低压成套电气柜】的图片条目（imageId）。只输出匹配的条目，不输出无关项。
            # 筛选判定标准（必须同时满足以下核心特征）
            ## 一、包含特征（必须满足至少一条）
            1. 文本中明确描述柜体内部的**元器件配置**，如开关、断路器、ATS、防雷器、多功能电表、铜排、零地排等。
            2. 文本中包含具体的**电气参数规格**，如电流等级（160A/3P、250A/3P、63A/2P）、极数、安装方式等。
            3. 文本中出现了**柜体结构或尺寸信息**（如 W×D×H 尺寸、进线出线方式、防护等级）。
            4. 图纸类型属于“面板图”、“电机框图”、“一次系统图”、“原理图”等。
            ## 二、排除特征（即使出现“柜”、“屏”、“配电”等字样，但只要符合以下任一条件即排除）
            1. **建筑平面图类**：主要描述隔断、走道、楼梯、电梯、机房区域划分、门窗位置、柱距等空间布局。关键词如“冷通道”、“热通道”、“假墙”、“钢瓶间”、“客梯”、“货梯”、“走道”、“前厅”等。
            2. **外部电缆/走线架类**：主要描述电缆型号（如 ZA-RVV）、敷设路径、长度、桥架/走线架规格（如“400mm宽铝合金走线架”）、垂直/水平走线路由。关键词如“走线架”、“桥架”、“导线计划表”、“电缆”、“冷媒管”、“冷凝水管”。
            3. **非成套柜设备类**：仅描述UPS主机本体、蓄电池单体/电池组、数据机柜（服务器机架）、列间空调、冷冻水空调等，这些不属于低压成套柜制造范围。
            4. **纯文字表格/说明类**：文本仅为设备配置汇总表、材料表、设计说明，未包含任何具体柜体的内部器件布局或系统拓扑。
            5. **电柜组装平面类**：仅描述柜体分布设置、柜体外观、柜体尺寸、柜体防护等级等，而未涉及内部电气元器件配置。
            # 关键区分技巧（重点注意）
            - 如果文本中出现“头柜”或“配电屏”字样，但只用于空间定位（如“头柜位于L列”、“UPS输出屏在电力室”），而无内部开关配置，则**排除**。
            - 如果文本中出现“头柜”或“配电屏”，且紧随其后描述“250A/3P”、“输出63A/2P×6”等内部器件，则**保留**。
            # 输出格式
            只返回 JSON，不要 Markdown。格式："
            {"selected":[{"imageId":"...","cabinetType":"...","reason":"说明为什么保留"}]}。
            只要你在 selected 中输出了合法的 imageId，系统就会把它作为候选项；不要输出 confidence 或评分字段。\n\n输入：'''
            + json.dumps(
                [
                    {
                        "imageId": image["imageId"],
                        "text": image["text"],
                    }
                    for image in images
                ],
                ensure_ascii=False,
            )
        )

    @staticmethod
    def _normalize_llm_result(value: Any, images: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise CadRegionFilterError("LLM 返回结果必须是 JSON 对象")
        source_by_id = {image["imageId"]: image for image in images}
        selected: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in value.get("selected", []):
            if not isinstance(item, dict):
                continue
            image_id = str(item.get("imageId") or "").strip()
            source = source_by_id.get(image_id)
            if source is None or image_id in seen:
                continue
            selected.append({
                "imageId": image_id,
                "cabinetType": str(item.get("cabinetType") or "").strip(),
                "reason": str(item.get("reason") or "模型未提供理由").strip(),
                "text": source["text"],
                "imageFile": source["imageFile"],
            })
            seen.add(image_id)
        return {"selected": selected, "method": "text_llm"}

    @staticmethod
    def _has_cabinet_evidence(text_values: list[str]) -> bool:
        searchable = " ".join(text_values).upper()
        cabinet_terms = (
            "配电柜", "配电箱", "控制柜", "动力柜", "开关柜", "低压柜", "成套柜",
            "进线柜", "出线柜", "计量柜", "补偿柜", "馈线柜", "联络柜", "交流列头柜",
            "柜体", "柜内", "柜式结构", "上进线", "下出线",
        )
        if any(term in searchable for term in cabinet_terms):
            return True

        component_terms = (
            "断路器", "塑壳断路器", "框架断路器", "接触器", "继电器", "熔断器",
            "母排", "母线", "MCCB", "ACB", "MCB", "SPD", "QF", "KM",
        )
        component_hits = sum(1 for term in component_terms if term in searchable)
        circuit_markers = sum(
            1 for marker in ("A路", "B路", "进线", "出线", "馈线", "回路", "柜号")
            if marker in searchable
        )
        excluded_terms = (
            "建筑平面", "房间", "机房说明", "空调系统", "制冷", "UPS主机",
            "施工说明", "改造说明", "现状说明",
        )
        if any(term in searchable for term in excluded_terms) and component_hits < 3:
            return False
        return component_hits >= 3 and circuit_markers >= 1

    @staticmethod
    def _safe_name(value: str) -> str:
        return re.sub(r"[<>:\"/\\|?*]", "_", value.strip()) or "unknown"
