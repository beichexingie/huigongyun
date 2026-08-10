from __future__ import annotations

import base64
import json
import mimetypes
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable


class LlmError(RuntimeError):
    pass


def extract_json(text: str) -> dict[str, Any]:
    value = text.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        value = "\n".join(line for line in lines if not line.strip().startswith("``"))
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        start = value.find("{")
        end = value.rfind("}")
        if start < 0 or end <= start:
            raise LlmError("模型输出不是有效 JSON")
        try:
            parsed = json.loads(value[start:end + 1])
        except json.JSONDecodeError as exc:
            raise LlmError(f"模型输出 JSON 解析失败: {exc}") from exc
    if not isinstance(parsed, dict):
        raise LlmError("模型输出 JSON 顶层必须是对象")
    return parsed


class CompatibleChatClient:
    def __init__(
        self,
        api_url: str,
        api_key: str,
        model: str,
        timeout: int = 90,
        use_system_proxy: bool = False,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
        thinking: str | None = None,
        json_mode: bool = False,
    ) -> None:
        self.api_url = api_url
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.use_system_proxy = use_system_proxy
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort or ""
        self.thinking = thinking or ""
        self.json_mode = json_mode

    def chat(
        self,
        messages: list[dict[str, Any]],
        stream: bool = False,
        on_delta: Callable[[str], None] | None = None,
    ) -> str:
        if not self.api_url or not self.api_key or not self.model:
            raise LlmError("模型 API 配置不完整")
        sdk_result = self._chat_with_openai_sdk(messages, stream, on_delta)
        if sdk_result is not None:
            return sdk_result
        if stream:
            raise LlmError("当前环境未安装 OpenAI SDK，不能流式接收模型输出")
        return self._chat_with_urllib(messages)

    def _chat_with_openai_sdk(
        self,
        messages: list[dict[str, Any]],
        stream: bool,
        on_delta: Callable[[str], None] | None,
    ) -> str | None:
        try:
            import httpx
            from openai import OpenAI
        except ImportError:
            return None
        base_url = self.api_url.removesuffix("/chat/completions").rstrip("/")
        try:
            http_client = httpx.Client(trust_env=self.use_system_proxy)
            client = OpenAI(
                base_url=base_url,
                api_key=self.api_key,
                timeout=self.timeout,
                # The provider may reject a burst even with one worker; let
                # the SDK apply its bounded retry policy for 429/5xx.
                max_retries=2,
                http_client=http_client,
            )
            request_args: dict[str, Any] = {"model": self.model, "messages": messages, "stream": stream}
            if self.max_tokens:
                request_args["max_tokens"] = self.max_tokens
            if self.reasoning_effort:
                request_args["reasoning_effort"] = self.reasoning_effort
            if self.thinking in {"enabled", "disabled"}:
                request_args["thinking"] = {"type": self.thinking}
            if self.json_mode and not stream:
                request_args["response_format"] = {"type": "json_object"}
            response = client.chat.completions.create(**request_args)
            if stream:
                chunks: list[str] = []
                for chunk in response:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta.content
                    if delta:
                        chunks.append(delta)
                        if on_delta:
                            on_delta(delta)
                content = "".join(chunks)
                if not content:
                    raise LlmError("流式模型响应为空")
                return content
            message = response.choices[0].message
            content = message.content
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text") or "")
                    for part in content
                    if isinstance(part, dict)
                )
            if not isinstance(content, str):
                raise LlmError("模型响应内容不是文本")
            if not content.strip():
                reasoning = getattr(message, "reasoning_content", None)
                suffix = f"；reasoning_content 长度={len(reasoning)}" if isinstance(reasoning, str) else ""
                raise LlmError("模型响应内容为空" + suffix)
            return content
        except Exception as exc:
            # SDK errors are converted to the same application-level error as urllib errors.
            if exc.__class__.__module__.startswith("openai") or exc.__class__.__module__.startswith("httpx"):
                raise LlmError(f"模型请求失败: {exc}") from exc
            raise

    def _chat_with_urllib(self, messages: list[dict[str, Any]]) -> str:
        body: dict[str, Any] = {"model": self.model, "messages": messages}
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        if self.thinking in {"enabled", "disabled"}:
            body["thinking"] = {"type": self.thinking}
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self.api_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        opener = urllib.request.build_opener() if self.use_system_proxy else urllib.request.build_opener(urllib.request.ProxyHandler({}))
        body: dict[str, Any] | None = None
        for attempt in range(3):
            try:
                with opener.open(request, timeout=self.timeout) as response:
                    body = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                response_text = exc.read().decode("utf-8", errors="replace")[:2000]
                retry_after = exc.headers.get("Retry-After")
                request_id = exc.headers.get("X-Request-Id") or exc.headers.get("X-Tt-Logid")
                if exc.code in {429, 500, 502, 503, 504} and attempt < 2:
                    try:
                        delay = min(max(float(retry_after or 0), 0.0), 30.0)
                    except ValueError:
                        delay = 0.0
                    time.sleep(delay or 2 ** attempt)
                    continue
                details = [f"HTTP {exc.code}"]
                if retry_after:
                    details.append(f"Retry-After={retry_after}")
                if request_id:
                    details.append(f"request_id={request_id}")
                if response_text:
                    details.append(f"response={response_text}")
                raise LlmError("模型请求失败: " + "; ".join(details)) from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt < 2 and isinstance(exc, (urllib.error.URLError, TimeoutError)):
                    time.sleep(2 ** attempt)
                    continue
                raise LlmError(f"模型请求失败: {exc}") from exc
        if body is None:
            raise LlmError("模型请求失败: 重试后仍没有得到响应")
        try:
            content = body["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text") or "")
                    for part in content
                    if isinstance(part, dict)
                )
            if not isinstance(content, str) or not content.strip():
                raise LlmError("模型响应内容为空")
            return content
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmError("模型响应缺少 choices.message.content") from exc


def image_to_base64_data_url(
    path: Path,
    max_dimension: int = 0,
    jpeg_quality: int = 88,
) -> str:
    """Encode the complete original image as an API-ready PNG Base64 data URL."""
    if not path.is_file():
        raise LlmError(f"图像文件不存在: {path}")
    if max_dimension > 0:
        try:
            import fitz

            pixmap = fitz.Pixmap(str(path))
            largest_side = max(pixmap.width, pixmap.height)
            if largest_side > max_dimension:
                # PyMuPDF shrinks by powers of two; one step is enough for Project A.
                shrink_steps = 0
                while largest_side / (2 ** shrink_steps) > max_dimension:
                    shrink_steps += 1
                pixmap.shrink(shrink_steps)
                jpeg = pixmap.tobytes("jpeg", jpg_quality=jpeg_quality)
                encoded = base64.b64encode(jpeg).decode("ascii")
                return f"data:image/jpeg;base64,{encoded}"
        except Exception:
            # Original bytes remain a safe fallback if optional image conversion fails.
            pass
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"
