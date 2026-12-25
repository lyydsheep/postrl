from __future__ import annotations

import json
import urllib.request
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from postrl.schemas.trajectory import ToolCall


class LLMResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thought: str = ""
    tool_call: ToolCall | None = None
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


class OpenAICompatibleClient:
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        temperature: float = 0.0,
        timeout_sec: int = 120,
        model_version: str | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.timeout_sec = timeout_sec
        self.model_version = model_version or model

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": self.temperature,
        }
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=self.timeout_sec) as response:
            data = json.loads(response.read().decode("utf-8"))

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("LLM response contained no choices")

        message = choices[0].get("message") or {}
        thought = message.get("content") or ""
        tool_calls = message.get("tool_calls") or []
        tool_call = _parse_tool_call(tool_calls[0]) if tool_calls else None

        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)

        return LLMResponse(
            thought=thought,
            tool_call=tool_call,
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
