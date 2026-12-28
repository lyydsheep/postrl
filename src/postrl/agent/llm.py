from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from postrl.schemas.trajectory import ToolCall


class LLMResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thought: str = ""
    reasoning_content: str | None = None
    tool_call: ToolCall | None = None
    raw_tool_call: dict[str, Any] | None = None
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)


@runtime_checkable
class LLMClient(Protocol):
    model_version: str

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse: ...


def _parse_tool_call(raw_tool_call: dict[str, Any]) -> ToolCall:
    function = raw_tool_call.get("function") or {}
    raw_name = function.get("name")
    name = raw_name.strip() if isinstance(raw_name, str) else ""
    if not name:
        return ToolCall(
            name="__invalid_tool__",
            arguments={"__parse_error__": "tool call missing non-empty function name"},
        )

    raw_args = function.get("arguments", "{}")
    if isinstance(raw_args, dict):
        arguments: dict[str, Any] = raw_args
    elif isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args) if raw_args.strip() else {}
        except json.JSONDecodeError as exc:
            arguments = {"__raw_arguments__": raw_args, "__parse_error__": str(exc)}
        else:
            if isinstance(parsed, dict):
                arguments = parsed
            else:
                arguments = {
                    "__raw_arguments__": raw_args,
                    "__parse_error__": f"expected JSON object, got {type(parsed).__name__}",
                }
    else:
        arguments = {
            "__raw_arguments__": repr(raw_args),
            "__parse_error__": f"unexpected arguments type: {type(raw_args).__name__}",
        }

    return ToolCall(name=name, arguments=arguments)


_RETRYABLE_HTTP_CODES = frozenset({429, 500, 502, 503, 504})


class OpenAICompatibleClient:
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        temperature: float = 0.0,
        timeout_sec: int = 120,
        model_version: str | None = None,
        max_retries: int = 3,
        retry_backoff_sec: float = 2.0,
        reasoning_effort: str | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.timeout_sec = timeout_sec
        self.model_version = model_version or model
        self.max_retries = max_retries
        self.retry_backoff_sec = retry_backoff_sec
        self.reasoning_effort = reasoning_effort

    def _post_json(self, request: urllib.request.Request) -> dict[str, Any]:
        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_sec) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code not in _RETRYABLE_HTTP_CODES or attempt >= self.max_retries:
                    raise
                delay = self.retry_backoff_sec * (2**attempt)
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after and retry_after.isdigit():
                    delay = max(delay, min(float(retry_after), 60.0))
                time.sleep(delay)
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError):
                if attempt >= self.max_retries:
                    raise
                time.sleep(self.retry_backoff_sec * (2**attempt))
        raise RuntimeError("unreachable retry loop")

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        url = f"{self.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": self.temperature,
        }
        if self.reasoning_effort is not None:
            payload["reasoning_effort"] = self.reasoning_effort
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        data = self._post_json(request)

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("LLM response contained no choices")

        message = choices[0].get("message") or {}
        thought = message.get("content") or ""
        raw_reasoning = message.get("reasoning_content")
        reasoning_content = raw_reasoning if isinstance(raw_reasoning, str) else None
        tool_calls = message.get("tool_calls") or []
        raw_tool_call = dict(tool_calls[0]) if tool_calls else None
        tool_call = _parse_tool_call(raw_tool_call) if raw_tool_call is not None else None

        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)

        return LLMResponse(
            thought=thought,
            reasoning_content=reasoning_content,
            tool_call=tool_call,
            raw_tool_call=raw_tool_call,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )


class ScriptedLLMClient:
    def __init__(
        self,
        responses: list[LLMResponse],
        model_version: str = "scripted-v0",
    ) -> None:
        self._responses = list(responses)
        self._index = 0
        self.model_version = model_version
        self.recorded_messages: list[list[dict[str, Any]]] = []

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        self.recorded_messages.append([dict(m) for m in messages])
        if self._index >= len(self._responses):
            raise IndexError("ScriptedLLMClient exhausted all scripted responses")
        response = self._responses[self._index]
        self._index += 1
        return response
