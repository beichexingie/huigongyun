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
        self.last_response_diagnostics: dict[str, Any] = {}

    def copy_with(
        self,
        *,
        thinking: str | None = None,
        json_mode: bool | None = None,
        max_tokens: int | None = None,
    ) -> "CompatibleChatClient":
        """Create a stage-specific client without changing global settings."""
        return CompatibleChatClient(
            api_url=self.api_url,
            api_key=self.api_key,
            model=self.model,
            timeout=self.timeout,
            use_system_proxy=self.use_system_proxy,
            max_tokens=self.max_tokens if max_tokens is None else max_tokens,
            reasoning_effort=self.reasoning_effort,
            thinking=self.thinking if thinking is None else thinking,
            json_mode=self.json_mode if json_mode is None else json_mode,
        )

    def _extension_payload(self, include_thinking: bool = True, include_reasoning: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if include_reasoning and self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if include_thinking and self.thinking in {"enabled", "disabled"}:
            payload["thinking"] = {"type": self.thinking}
        return payload

    def _extension_candidates(self) -> list[dict[str, Any]]:
        candidates = [
            self._extension_payload(True, True),
            self._extension_payload(True, False),
            self._extension_payload(False, True),
            {},
        ]
        unique: list[dict[str, Any]] = []
        for candidate in candidates:
            if candidate not in unique:
                unique.append(candidate)
        return unique

    def _sdk_request_args(self, messages: list[dict[str, Any]], stream: bool, extensions: dict[str, Any]) -> dict[str, Any]:
        request_args: dict[str, Any] = {"model": self.model, "messages": messages, "stream": stream}
        if self.max_tokens:
            request_args["max_tokens"] = self.max_tokens
        if self.json_mode and not stream:
            request_args["response_format"] = {"type": "json_object"}
        if extensions:
            # OpenAI SDK reserves top-level keyword arguments. extra_body keeps
            # provider-specific fields in the JSON request body without causing
            # Completions.create() to reject them locally.
            request_args["extra_body"] = extensions
        return request_args

    @staticmethod
    def _message_text(message: Any) -> str:
        content = getattr(message, "content", None)
        if isinstance(content, list):
            content = "".join(
                str(part.get("text") or "")
                for part in content
                if isinstance(part, dict)
            )
        if isinstance(content, str) and content.strip():
            return content
        return ""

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
        candidates = self._extension_candidates()
        last_error: Exception | None = None
        for extensions in candidates:
            try:
                return self._chat_with_urllib(messages, extensions)
            except LlmError as exc:
                if extensions and self._is_extension_rejection(exc):
                    last_error = exc
                    continue
                raise
        raise LlmError(f"模型扩展参数兼容失败：{last_error}")

    def chat_json(
        self,
        messages: list[dict[str, Any]],
        max_attempts: int = 3,
    ) -> tuple[str, dict[str, Any]]:
        """Request a JSON object and repair malformed responses with bounded retries."""
        if max_attempts < 1:
            raise ValueError("max_attempts 必须大于 0")
        request_messages = list(messages)
        errors: list[str] = []
        for attempt in range(1, max_attempts + 1):
            response = self.chat(request_messages)
            try:
                return response, extract_json(response)
            except LlmError as exc:
                errors.append(f"第 {attempt} 次 JSON 解析失败：{exc}")
                if attempt >= max_attempts:
                    break
                request_messages = [
                    *messages,
                    {"role": "assistant", "content": response[-30_000:]},
                    {
                        "role": "user",
                        "content": (
                            "上一次回答不是可解析的 JSON 对象。请在不改变原任务事实和约束的前提下，"
                            "仅修复输出格式：直接返回一个严格合法的 JSON 对象，不要 Markdown、"
                            "不要解释、不要额外文本。"
                        ),
                    },
                ]
        raise LlmError("模型输出 JSON 解析失败，已自动重试 " + str(max_attempts) + " 次：" + "；".join(errors))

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
            candidates = self._extension_candidates()
            last_extension_error: Exception | None = None
            response = None
            for index, extensions in enumerate(candidates):
                try:
                    response = client.chat.completions.create(
                        **self._sdk_request_args(messages, stream, extensions)
                    )
                    break
                except Exception as exc:
                    if extensions and self._is_extension_rejection(exc) and index < len(candidates) - 1:
                        last_extension_error = exc
                        continue
                    raise
            if response is None:
                raise LlmError(f"模型扩展参数兼容失败：{last_extension_error}")
            if stream:
                chunks: list[str] = []
                for chunk in response:
                    if not chunk.choices:
                        continue
                    delta = getattr(chunk.choices[0].delta, "content", None)
                    if delta:
                        chunks.append(delta)
                        if on_delta:
                            on_delta(delta)
                content = "".join(chunks)
                if not content:
                    raise LlmError("流式模型响应为空")
                return content
            message = response.choices[0].message
            content = self._message_text(message)
            reasoning = getattr(message, "reasoning_content", None)
            self.last_response_diagnostics = {
                "finish_reason": getattr(response.choices[0], "finish_reason", None),
                "content_chars": len(content),
                "reasoning_chars": len(reasoning) if isinstance(reasoning, str) else 0,
                "has_content": bool(content.strip()),
                "has_reasoning_content": bool(isinstance(reasoning, str) and reasoning.strip()),
            }
            if not content:
                if isinstance(reasoning, str) and reasoning.strip():
                    raise LlmError("模型仅返回 reasoning_content，未返回最终 content")
                raise LlmError("模型响应内容为空")
            return content
        except Exception as exc:
            # SDK errors are converted to the same application-level error as urllib errors.
            if exc.__class__.__module__.startswith("openai") or exc.__class__.__module__.startswith("httpx"):
                raise LlmError(f"模型请求失败: {exc}") from exc
            raise

    @staticmethod
    def _is_extension_rejection(exc: Exception) -> bool:
        text = str(exc).lower()
        markers = (
            "thinking", "reasoning_effort", "unexpected keyword", "extra_body",
            "unknown parameter", "unsupported parameter", "invalid parameter",
        )
        return any(marker in text for marker in markers)

    def _chat_with_urllib(self, messages: list[dict[str, Any]], extensions: dict[str, Any] | None = None) -> str:
        body: dict[str, Any] = {"model": self.model, "messages": messages}
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        if extensions:
            body.update(extensions)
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
                if extensions and exc.code in {400, 422} and self._is_extension_rejection_text(response_text):
                    candidates = self._extension_candidates()
                    current_index = candidates.index(extensions) if extensions in candidates else 0
                    if current_index < len(candidates) - 1:
                        return self._chat_with_urllib(messages, candidates[current_index + 1])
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
            message = body["choices"][0]["message"]
            content = message.get("content") if isinstance(message, dict) else None
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text") or "")
                    for part in content
                    if isinstance(part, dict)
                )
            if not isinstance(content, str):
                content = ""
            reasoning = message.get("reasoning_content") if isinstance(message, dict) else None
            choice = body.get("choices", [{}])[0]
            self.last_response_diagnostics = {
                "finish_reason": choice.get("finish_reason") if isinstance(choice, dict) else None,
                "content_chars": len(content),
                "reasoning_chars": len(reasoning) if isinstance(reasoning, str) else 0,
                "has_content": bool(content.strip()),
                "has_reasoning_content": bool(isinstance(reasoning, str) and reasoning.strip()),
            }
            if not content.strip():
                if isinstance(reasoning, str) and reasoning.strip():
                    raise LlmError("模型仅返回 reasoning_content，未返回最终 content")
                raise LlmError("模型响应内容为空")
            return content
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmError("模型响应缺少 choices.message.content") from exc

    @staticmethod
    def _is_extension_rejection_text(text: str) -> bool:
        lowered = text.lower()
        markers = (
            "thinking", "reasoning_effort", "unknown parameter", "unsupported parameter",
            "invalid parameter", "extra_body", "unexpected keyword",
        )
        return any(marker in lowered for marker in markers)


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
