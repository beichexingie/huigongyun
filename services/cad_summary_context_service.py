from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from services.llm_client import CompatibleChatClient, LlmError
from services.cad_region_service import decode_cad_text


class CadSummaryContextError(ValueError):
    pass


CONTEXT_PROMPT = """
# 角色
你是一个低压成套电气报价工程师，精通配电柜、动力柜、控制柜的元器件选型与柜体结构。

# 任务
从提供的图纸OCR文本中，提取与低压成套电气柜报价直接相关的信息，按柜体逐台输出。

# 提取规则
## 一、只提取以下内容
1. 低压成套柜体：名称、数量、规格/尺寸，一定要精确描述，不能模糊。关于柜体数量一定要特别注意，这是非常关键的信息，要确保准确无误。
2. 柜内元器件：型号、规格（电流/极数/电压）、品牌要求、数量（按柜体分类），精确描述
3. 动作识别："新增/更换"="需采购报价"，"利旧/不在本次范围"="不报价"

## 二、严格排除于低压成套电气无关的内容，例如以下内容
- 高压电柜、高压电气设备与本次报价无关
- 土建、消防、暖通、空调、给排水
- 外部电缆（如ZA-RVV）、走线架/桥架
- 数据机柜、PDU、UPS主机、蓄电池单体（蓄电池开关柜除外）
- 冷媒管、冷凝水管、通风管道

## 三、输出格式（精简）
### 一、柜体信息（需采购报价）
柜体名称 | 数量 | 柜体规格/尺寸

该柜含：元器件名称 | 型号/规格 | 数量 | 品牌要求

### 二、改造/新增项（需计费）
[动作]：设备名称，元器件、数量，动作内容

### 三、其他与报价相关的信息
（品牌、防护等级、进出线方式、颜色、认证等特殊要求，无则空）

## 四、输出原则
- 无明确信息的章节不输出
- 按柜体分别列出元器件，不混淆
- 只输出事实，不推测不臆造

# 输入
{summary_text}
""".strip()


MERGE_PROMPT = """
你是低压电气成套设备报价资料分析工程师。下面是同一张 CAD 图纸分块提取出的全局报价约束说明。
请合并重复事实、保留来源 imageId、保留冲突和待确认事项，不得增加原文没有的信息。

直接输出整齐中文文本，不要 JSON，不要 Markdown 代码块，并严格使用以下结构：
## 三、输出格式（精简）
### 一、柜体信息（需采购报价）
柜体名称 | 数量 | 柜体规格/尺寸

该柜含：元器件名称 | 型号/规格 | 数量 | 品牌要求

### 二、改造/新增项（需计费）
[动作]：设备名称，元器件、数量，动作内容

### 三、其他与报价相关的信息
（品牌、防护等级、进出线方式、颜色、认证等特殊要求，无则空）

## 四、输出原则
- 无明确信息的章节不输出
- 按柜体分别列出元器件，不混淆
- 只输出事实，不推测不臆造

分块结果：
{chunk_results}
""".strip()


class CadSummaryContextService:
    """Extract a readable, project-level CAD quote context from run_summary text."""

    MAX_CHARS_PER_CHUNK = 28_000

    def __init__(self, text_client_factory: Callable[[], CompatibleChatClient | None]) -> None:
        self.text_client_factory = text_client_factory

    def extract(
        self,
        summary: dict[str, Any],
        output_path: Path,
        progress: Callable[[str, str, int], None] | None = None,
    ) -> str:
        configured_client = self.text_client_factory()
        if configured_client is None:
            raise CadSummaryContextError("未配置文本模型，无法提取 CAD 全局报价约束")
        client = CompatibleChatClient(
            api_url=configured_client.api_url,
            api_key=configured_client.api_key,
            model=configured_client.model,
            timeout=configured_client.timeout,
            use_system_proxy=configured_client.use_system_proxy,
            max_tokens=configured_client.max_tokens,
            reasoning_effort=configured_client.reasoning_effort,
            thinking="enabled",
            json_mode=False,
        )
        blocks = self._summary_blocks(summary)
        if not blocks:
            text = self._empty_context()
            self._write(output_path, text)
            output_path.with_name("cad_summary_context_meta.json").write_text(
                json.dumps(
                    {
                        "response_field": "content",
                        "thinking": "enabled",
                        "validated": True,
                        "empty_source": True,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            return text
        chunks = self._chunks(blocks)
        results: list[str] = []
        total = max(1, len(chunks))
        for index, chunk in enumerate(chunks, 1):
            if progress:
                progress(
                    "cad_context_extracting",
                    f"正在提取 CAD 全局报价约束（{index}/{total}）",
                    int(index / total * 70),
                )
            prompt = CONTEXT_PROMPT.replace("{summary_text}", "\n\n".join(chunk))
            prompt_path = output_path.with_name(f"cad_summary_context_prompt_{index:02d}.txt")
            response_path = output_path.with_name(f"cad_summary_context_response_{index:02d}.txt")
            self._write(prompt_path, prompt)
            response = client.chat([{"role": "user", "content": prompt}])
            self._write(response_path, response)
            results.append(self._clean(response))
        if len(results) == 1:
            context = results[0]
        else:
            if progress:
                progress("cad_context_merging", "正在合并 CAD 全局报价约束", 85)
            merge_prompt = MERGE_PROMPT.replace(
                "{chunk_results}",
                "\n\n===== 分块结果 =====\n\n".join(results),
            )
            self._write(output_path.with_name("cad_summary_context_merge_prompt.txt"), merge_prompt)
            merge_response = client.chat([{"role": "user", "content": merge_prompt}])
            self._write(output_path.with_name("cad_summary_context_merge_response.txt"), merge_response)
            context = self._clean(merge_response)
        if not context:
            raise CadSummaryContextError("文本模型未返回 CAD 全局报价约束")
        self._write(output_path, context)
        output_path.with_name("cad_summary_context_meta.json").write_text(
            json.dumps(
                {
                    "response_field": "content",
                    "thinking": "enabled",
                    "validated": True,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        if progress:
            progress("cad_context_completed", "CAD 全局报价约束已生成", 100)
        return context

    @staticmethod
    def _summary_blocks(summary: dict[str, Any]) -> list[str]:
        images = summary.get("images")
        if not isinstance(images, list):
            return []
        blocks: list[str] = []
        seen: set[tuple[str, ...]] = set()
        for image in images:
            if not isinstance(image, dict):
                continue
            image_id = str(image.get("imageId") or "").strip()
            raw_text = image.get("text")
            if isinstance(raw_text, list):
                values = [
                    decoded
                    for value in raw_text
                    if (decoded := decode_cad_text(value).strip())
                ]
            else:
                decoded = decode_cad_text(raw_text).strip()
                values = [decoded] if decoded else []
            normalized = tuple(dict.fromkeys(values))
            if not image_id or not normalized or normalized in seen:
                continue
            seen.add(normalized)
            relevance = image.get("quoteRelevance")
            blocks.append(
                f"来源 imageId：{image_id}\n"
                f"已有报价相关度：{relevance if relevance is not None else '未知'}\n"
                f"文字：{' | '.join(normalized)}"
            )
        return blocks

    @classmethod
    def _chunks(cls, blocks: list[str]) -> list[list[str]]:
        chunks: list[list[str]] = []
        current: list[str] = []
        size = 0
        for block in blocks:
            block_size = len(block) + 2
            if current and size + block_size > cls.MAX_CHARS_PER_CHUNK:
                chunks.append(current)
                current = []
                size = 0
            if block_size > cls.MAX_CHARS_PER_CHUNK:
                for start in range(0, len(block), cls.MAX_CHARS_PER_CHUNK):
                    part = block[start:start + cls.MAX_CHARS_PER_CHUNK]
                    if current:
                        chunks.append(current)
                        current = []
                        size = 0
                    chunks.append([part])
                continue
            current.append(block)
            size += block_size
        if current:
            chunks.append(current)
        return chunks

    @staticmethod
    def _clean(value: str) -> str:
        text = str(value or "").strip()
        if text.startswith("```"):
            text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("```"))
        return text.strip()

    @staticmethod
    def _write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.rstrip() + "\n", encoding="utf-8")

    @staticmethod
    def _empty_context() -> str:
        return """一、柜体及成套设备变更
无明确事实

二、柜内元器件及材料要求
无明确事实

三、供货、拆除、利旧与排除范围
无明确事实

四、数量、型号和范围冲突
无明确事实

五、对 CAD BOM 查缺补漏的明确约束
无明确事实"""
