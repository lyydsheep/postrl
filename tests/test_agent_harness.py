from __future__ import annotations

import difflib
import http.client
import io
import json
import shlex
import urllib.error
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from unittest.mock import patch

import pytest

from postrl.agent import (
    HARNESS_VERSION,
    TOOL_SCHEMAS,
    AgentHarness,
    LLMClient,
    LLMResponse,
    OpenAICompatibleClient,
    ScriptedLLMClient,
    load_trajectories_jsonl,
    save_trajectory_jsonl,
)
from postrl.sandbox.base import ExecResult, SandboxBackend, SandboxConfig
from postrl.schemas.task import TaskSpec
from postrl.schemas.trajectory import StopReason, ToolCall

VALID_SHA = "0123456789abcdef" * 2 + "01234567"


class FakeSandbox:
    def __init__(
        self,
        files: dict[str, str],
        test_result: ExecResult | None = None,
    ) -> None:
        self._initial_files = dict(files)
        self._files = dict(files)
        self._test_result = test_result or ExecResult(
            exit_code=0, stdout="1 passed", stderr="", truncated=False, duration_ms=12
        )
        self.commands: list[str] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def start(self, config: SandboxConfig) -> None:
        return None

    def exec(self, cmd: str, timeout: int | None = None) -> ExecResult:
        self.commands.append(cmd)
        if cmd.startswith("grep "):
            parts = shlex.split(cmd)
            sep_idx = parts.index("--")
            query = parts[sep_idx + 1]
            target_path = parts[sep_idx + 2]
            hits: list[str] = []
            for path, content in sorted(self._files.items()):
                if path == target_path or path.startswith(f"{target_path.rstrip('/')}/"):
                    for lineno, line in enumerate(content.splitlines(), start=1):
                        if query in line:
                            hits.append(f"{path}:{lineno}:{line}")
            if hits:
                return ExecResult(exit_code=0, stdout="\n".join(hits), stderr="")
            return ExecResult(exit_code=1, stdout="", stderr="")
        return self._test_result

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        if path not in self._files:
            raise FileNotFoundError(path)
        lines = self._files[path].splitlines()
        return "\n".join(lines[start_line - 1 : end_line])

    def write_file(self, path: str, content: str) -> None:
        self._files[path] = content

    def apply_patch(self, patch_text: str) -> ExecResult:
        return ExecResult(exit_code=0, stdout="", stderr="")

    def get_diff(self) -> str:
        chunks: list[str] = []
        for path in sorted(set(self._initial_files) | set(self._files)):
            before = self._initial_files.get(path, "").splitlines(keepends=True)
            after = self._files.get(path, "").splitlines(keepends=True)
            if before != after:
                diff = difflib.unified_diff(
                    before,
                    after,
                    fromfile=f"a/{path}",
                    tofile=f"b/{path}",
                )
                chunks.append("".join(diff))
        return "".join(chunks)

    def close(self) -> None:
        return None


def _make_task() -> TaskSpec:
    return TaskSpec(
        task_id="demo-001",
        repo="acme/mathlib",
        repo_url="https://example.com/acme/mathlib.git",
        license="MIT",
        base_commit=VALID_SHA,
        env_image="postrl/mathlib:py311",
        test_cmd="pytest -q",
        issue_text="add() subtracts instead of adding two integers.",
        test_patch="SECRET_TEST_PATCH_MARKER_98765",
        gold_patch="SECRET_GOLD_PATCH_MARKER_12345",
        fail_to_pass=["tests/test_calc.py::test_add"],
        pass_to_pass=["tests/test_calc.py::test_mul"],
        split="train",
    )


def test_happy_path_multiturn_loop_and_no_secret_leak() -> None:
    sandbox = FakeSandbox(
        files={
            "src/calc.py": "def add(a, b):\n    return a - b\n\ndef mul(a, b):\n    return a * b\n"
        },
        test_result=ExecResult(
            exit_code=0,
            stdout="2 passed in 0.01s",
            stderr="",
            truncated=True,
            duration_ms=10,
        ),
    )
    assert isinstance(sandbox, SandboxBackend)

    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="Search for def add",
                tool_call=ToolCall(name="search_code", arguments={"query": "def add"}),
                prompt_tokens=100,
                completion_tokens=20,
            ),
            LLMResponse(
                thought="Read calc.py",
                tool_call=ToolCall(
                    name="read_file",
                    arguments={"path": "src/calc.py", "start_line": 1, "end_line": 10},
                ),
                prompt_tokens=140,
                completion_tokens=25,
            ),
            LLMResponse(
                thought="Fix subtraction to addition",
                tool_call=ToolCall(
                    name="edit_file",
                    arguments={
                        "path": "src/calc.py",
                        "old_text": "    return a - b",
                        "new_text": "    return a + b",
                    },
                ),
                prompt_tokens=180,
                completion_tokens=30,
            ),
            LLMResponse(
                thought="Run test suite",
                tool_call=ToolCall(name="run_tests", arguments={"cmd": "pytest -q"}),
                prompt_tokens=210,
                completion_tokens=15,
            ),
            LLMResponse(
                thought="Tests pass, finishing up",
                tool_call=ToolCall(name="finish", arguments={"summary": "Fixed add() operator."}),
                prompt_tokens=240,
                completion_tokens=18,
            ),
        ],
        model_version="scripted-test-v1",
    )
    assert isinstance(llm, LLMClient)

    task = _make_task()
    harness = AgentHarness(llm=llm, max_steps=10)
    trajectory = harness.run(task=task, sandbox=sandbox, run_id="run-happy-1")

    assert trajectory.run_id == "run-happy-1"
    assert trajectory.task_id == task.task_id
    assert trajectory.split == task.split
    assert trajectory.model_version == "scripted-test-v1"
    assert trajectory.harness_version == HARNESS_VERSION == "0.2.0"
    assert trajectory.stop_reason is StopReason.FINISHED
    assert [s.step_index for s in trajectory.steps] == [0, 1, 2, 3, 4]
    assert "src/calc.py:1:def add(a, b):" in trajectory.steps[0].observation
    assert "[step 1/10, 9 remaining]" in trajectory.steps[0].observation
    assert "1: def add(a, b):" in trajectory.steps[1].observation
    assert "2:     return a - b" in trajectory.steps[1].observation
    assert "Successfully edited" in trajectory.steps[2].observation
    assert trajectory.steps[3].exit_code == 0
    assert trajectory.steps[3].truncated is True
    assert "2 passed in 0.01s" in trajectory.steps[3].observation
    assert trajectory.steps[4].observation == "Fixed add() operator."

    expected_tokens = sum(s.prompt_tokens + s.completion_tokens for s in trajectory.steps)
    assert trajectory.total_tokens == expected_tokens == 978
    assert trajectory.total_latency_ms == sum(s.latency_ms for s in trajectory.steps)
    assert "-    return a - b" in trajectory.final_patch
    assert "+    return a + b" in trajectory.final_patch

    all_sent_text = json.dumps(llm.recorded_messages)
    assert task.gold_patch not in all_sent_text
    assert task.test_patch not in all_sent_text
    assert task.issue_text in all_sent_text
    assert task.repo in all_sent_text


def test_edit_file_error_recovery() -> None:
    sandbox = FakeSandbox(
        files={
            "src/dup.py": "def f():\n    x = 1\n    return x\n\ndef g():\n    x = 1\n    return x\n"
        }
    )
    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="Try non-existent snippet",
                tool_call=ToolCall(
                    name="edit_file",
                    arguments={
                        "path": "src/dup.py",
                        "old_text": "    x = 999",
                        "new_text": "    x = 2",
                    },
                ),
            ),
            LLMResponse(
                thought="Try ambiguous snippet",
                tool_call=ToolCall(
                    name="edit_file",
                    arguments={
                        "path": "src/dup.py",
                        "old_text": "    x = 1",
                        "new_text": "    x = 2",
                    },
                ),
            ),
            LLMResponse(
                thought="Include surrounding context for g()",
                tool_call=ToolCall(
                    name="edit_file",
                    arguments={
                        "path": "src/dup.py",
                        "old_text": "def g():\n    x = 1",
                        "new_text": "def g():\n    x = 2",
                    },
                ),
            ),
            LLMResponse(
                thought="Done",
                tool_call=ToolCall(name="finish", arguments={"summary": "Updated g()."}),
            ),
        ]
    )

    trajectory = AgentHarness(llm=llm, max_steps=10).run(_make_task(), sandbox)

    assert trajectory.stop_reason is StopReason.FINISHED
    assert "not found" in trajectory.steps[0].observation.lower()
    assert "matched 2 times" in trajectory.steps[1].observation.lower()
    assert "Successfully edited" in trajectory.steps[2].observation
    assert "+    x = 2" in trajectory.final_patch
    assert sandbox.read_file("src/dup.py", 1, 20).count("x = 1") == 1


def test_unknown_tool_and_no_tool_do_not_crash() -> None:
    sandbox = FakeSandbox(files={"src/a.py": "val = 1\n"})
    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="Call nonexistent tool",
                tool_call=ToolCall(name="delete_everything", arguments={"force": True}),
            ),
            LLMResponse(
                thought="Forgot to call a tool",
                tool_call=None,
            ),
            LLMResponse(
                thought="Finish cleanly",
                tool_call=ToolCall(name="finish", arguments={}),
            ),
        ]
    )

    trajectory = AgentHarness(llm=llm, max_steps=5).run(_make_task(), sandbox)

    assert trajectory.stop_reason is StopReason.FINISHED
    assert len(trajectory.steps) == 3
    assert "unknown tool" in trajectory.steps[0].observation.lower()
    assert trajectory.steps[1].tool_call.name == "__no_tool__"
    assert "no tool call" in trajectory.steps[1].observation.lower()


def test_max_steps_stops_and_captures_final_patch() -> None:
    sandbox = FakeSandbox(files={"src/app.py": "DEBUG = True\n"})
    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="Edit app.py",
                tool_call=ToolCall(
                    name="edit_file",
                    arguments={
                        "path": "src/app.py",
                        "old_text": "DEBUG = True",
                        "new_text": "DEBUG = False",
                    },
                ),
                prompt_tokens=50,
                completion_tokens=10,
            ),
            LLMResponse(
                thought="Keep reading without finishing",
                tool_call=ToolCall(name="read_file", arguments={"path": "src/app.py"}),
                prompt_tokens=60,
                completion_tokens=12,
            ),
        ]
    )

    trajectory = AgentHarness(llm=llm, max_steps=2).run(_make_task(), sandbox)

    assert trajectory.stop_reason is StopReason.MAX_STEPS
    assert len(trajectory.steps) == 2
    assert [s.step_index for s in trajectory.steps] == [0, 1]
    assert "-DEBUG = True" in trajectory.final_patch
    assert "+DEBUG = False" in trajectory.final_patch
    assert trajectory.total_tokens == 132


def test_jsonl_roundtrip(tmp_path: Path) -> None:
    sandbox = FakeSandbox(files={"src/calc.py": "def add(a, b):\n    return a - b\n"})
    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="Finish immediately",
                tool_call=ToolCall(name="finish", arguments={"summary": "ok"}),
                prompt_tokens=11,
                completion_tokens=7,
            ),
            LLMResponse(
                thought="Finish second run",
                tool_call=ToolCall(name="finish", arguments={"summary": "ok2"}),
                prompt_tokens=13,
                completion_tokens=9,
            ),
        ]
    )
    harness = AgentHarness(llm=llm, max_steps=5)
    t1 = harness.run(_make_task(), sandbox, run_id="run-1")
    t2 = harness.run(_make_task(), sandbox, run_id="run-2")

    out_path = tmp_path / "nested" / "trajectories.jsonl"
    save_trajectory_jsonl(t1, out_path)
    save_trajectory_jsonl(t2, out_path)

    loaded = load_trajectories_jsonl(out_path)
    assert loaded == [t1, t2]


class _FakeHTTPResponse(io.BytesIO):
    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


def test_openai_compatible_client_request_and_parsing() -> None:
    captured: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: int) -> _FakeHTTPResponse:
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        captured["auth"] = request.get_header("Authorization")
        captured["content_type"] = request.get_header("Content-type")
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        body = {
            "choices": [
                {
                    "message": {
                        "content": "Let me read the file.",
                        "tool_calls": [
                            {
                                "id": "call_abc",
                                "type": "function",
                                "function": {
                                    "name": "read_file",
                                    "arguments": json.dumps(
                                        {"path": "src/calc.py", "start_line": 1, "end_line": 50}
                                    ),
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 321, "completion_tokens": 45},
        }
        return _FakeHTTPResponse(json.dumps(body).encode("utf-8"))

    client = OpenAICompatibleClient(
        model="gpt-4o-mini",
        api_key="sk-test-key",
        base_url="https://api.example.com/v1/",
        temperature=0.2,
        timeout_sec=45,
        model_version="gpt-4o-mini-2026",
        reasoning_effort="max",
    )
    messages = [{"role": "user", "content": "Fix the bug"}]

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        resp = client.complete(messages=messages, tools=TOOL_SCHEMAS)

    assert client.model_version == "gpt-4o-mini-2026"
    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["method"] == "POST"
    assert captured["auth"] == "Bearer sk-test-key"
    assert captured["content_type"] == "application/json"
    assert captured["timeout"] == 45
    assert captured["payload"] == {
        "model": "gpt-4o-mini",
        "messages": messages,
        "tools": TOOL_SCHEMAS,
        "tool_choice": "auto",
        "temperature": 0.2,
        "reasoning_effort": "max",
    }

    assert resp.thought == "Let me read the file."
    assert resp.tool_call == ToolCall(
        name="read_file",
        arguments={"path": "src/calc.py", "start_line": 1, "end_line": 50},
    )
    assert resp.prompt_tokens == 321
    assert resp.completion_tokens == 45


def test_openai_compatible_client_handles_invalid_tool_json() -> None:
    def fake_urlopen(request: Any, timeout: int) -> _FakeHTTPResponse:
        body = {
            "choices": [
                {
                    "message": {
                        "content": "Broken JSON args",
                        "tool_calls": [
                            {
                                "id": "call_bad",
                                "type": "function",
                                "function": {
                                    "name": "edit_file",
                                    "arguments": "{not valid json",
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }
        return _FakeHTTPResponse(json.dumps(body).encode("utf-8"))

    client = OpenAICompatibleClient(model="demo", api_key="k")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        resp = client.complete(messages=[{"role": "user", "content": "hi"}], tools=TOOL_SCHEMAS)

    assert resp.tool_call is not None
    assert resp.tool_call.name == "edit_file"
    assert "__parse_error__" in resp.tool_call.arguments
    assert resp.tool_call.arguments["__raw_arguments__"] == "{not valid json"


def test_raw_tool_call_extra_content_roundtrips_for_gemini_thought_signature() -> None:
    raw_tc = {
        "id": "call_gemini_99",
        "type": "function",
        "extra_content": {"google": {"thought_signature": "sig_abc123"}},
        "function": {"name": "read_file", "arguments": '{"path": "src/a.py"}'},
    }
    sandbox = FakeSandbox(files={"src/a.py": "val = 1\n"})
    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="",
                tool_call=ToolCall(name="read_file", arguments={"path": "src/a.py"}),
                raw_tool_call=raw_tc,
            ),
            LLMResponse(
                thought="Done",
                tool_call=ToolCall(name="finish", arguments={"summary": "ok"}),
            ),
        ]
    )

    trajectory = AgentHarness(llm=llm, max_steps=5).run(_make_task(), sandbox)

    assert trajectory.stop_reason is StopReason.FINISHED
    turn2_messages = llm.recorded_messages[1]
    assistant_msg = next(m for m in turn2_messages if m["role"] == "assistant")
    tool_msg = next(m for m in turn2_messages if m["role"] == "tool")
    assert assistant_msg["tool_calls"][0]["id"] == "call_gemini_99"
    assert assistant_msg["tool_calls"][0]["extra_content"] == {
        "google": {"thought_signature": "sig_abc123"}
    }
    assert tool_msg["tool_call_id"] == "call_gemini_99"


def test_openai_compatible_client_retries_transient_errors_only() -> None:
    attempts = 0

    def flaky_urlopen(request: Any, timeout: int) -> _FakeHTTPResponse:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise http.client.RemoteDisconnected("dropped")
        if attempts == 2:
            raise urllib.error.HTTPError(
                request.full_url, 429, "Too Many Requests", hdrs={}, fp=io.BytesIO(b"rate limit")
            )
        body = {
            "choices": [{"message": {"content": "recovered"}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2},
        }
        return _FakeHTTPResponse(json.dumps(body).encode("utf-8"))

    client = OpenAICompatibleClient(
        model="demo", api_key="k", max_retries=3, retry_backoff_sec=0.0
    )
    with patch("urllib.request.urlopen", side_effect=flaky_urlopen):
        resp = client.complete(messages=[{"role": "user", "content": "hi"}], tools=TOOL_SCHEMAS)

    assert attempts == 3
    assert resp.thought == "recovered"

    bad_attempts = 0

    def bad_request_urlopen(request: Any, timeout: int) -> _FakeHTTPResponse:
        nonlocal bad_attempts
        bad_attempts += 1
        raise urllib.error.HTTPError(
            request.full_url, 400, "Bad Request", hdrs={}, fp=io.BytesIO(b"bad")
        )

    with (
        patch("urllib.request.urlopen", side_effect=bad_request_urlopen),
        pytest.raises(urllib.error.HTTPError),
    ):
        client.complete(messages=[{"role": "user", "content": "hi"}], tools=TOOL_SCHEMAS)

    assert bad_attempts == 1


def test_reasoning_content_roundtrips_for_thinking_models() -> None:
    sandbox = FakeSandbox(files={"src/a.py": "val = 1\n"})
    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="",
                reasoning_content="Need to inspect src/a.py first.",
                tool_call=ToolCall(name="read_file", arguments={"path": "src/a.py"}),
            ),
            LLMResponse(
                thought="All good.",
                tool_call=ToolCall(name="finish", arguments={"summary": "ok"}),
            ),
        ]
    )

    trajectory = AgentHarness(llm=llm, max_steps=5).run(_make_task(), sandbox)

    assert trajectory.stop_reason is StopReason.FINISHED
    assert trajectory.steps[0].thought == "Need to inspect src/a.py first."
    turn2_messages = llm.recorded_messages[1]
    assistant_msg = next(m for m in turn2_messages if m["role"] == "assistant")
    assert assistant_msg["reasoning_content"] == "Need to inspect src/a.py first."
    assert assistant_msg["content"] == ""


def test_system_prompt_suffix_and_whitespace_thought_fallback() -> None:
    from postrl.agent.harness import SYSTEM_PROMPT

    sandbox = FakeSandbox(files={"src/a.py": "val = 1\n"})
    suffix = "Before every tool call, state your hypothesis in 1-2 sentences."
    llm = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="   \n",
                reasoning_content="Inspecting src/a.py to check val.",
                tool_call=ToolCall(name="read_file", arguments={"path": "src/a.py"}),
            ),
            LLMResponse(
                thought="Done.",
                tool_call=ToolCall(name="finish", arguments={"summary": "ok"}),
            ),
        ]
    )

    traj = AgentHarness(llm=llm, max_steps=5, system_prompt_suffix=suffix).run(
        _make_task(), sandbox
    )
    assert llm.recorded_messages[0][0]["content"] == f"{SYSTEM_PROMPT}\n{suffix}"
    assert traj.steps[0].thought == "Inspecting src/a.py to check val."

    llm_default = ScriptedLLMClient(
        responses=[
            LLMResponse(
                thought="Done.",
                tool_call=ToolCall(name="finish", arguments={"summary": "ok"}),
            )
        ]
    )
    AgentHarness(llm=llm_default, max_steps=5).run(_make_task(), sandbox)
    assert llm_default.recorded_messages[0][0]["content"] == SYSTEM_PROMPT
