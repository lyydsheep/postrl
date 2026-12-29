from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from postrl.agent.llm import LLMClient
from postrl.agent.tools import TOOL_SCHEMAS, ToolDispatchResult, dispatch_tool
from postrl.sandbox.base import SandboxBackend
from postrl.schemas.task import TaskSpec
from postrl.schemas.trajectory import StepRecord, StopReason, ToolCall, Trajectory

HARNESS_VERSION = "0.2.0"

SYSTEM_PROMPT = (
    "You are a software engineering agent tasked with fixing a bug in a repository.\n"
    "Environment: Python, project dependencies, and pytest are pre-installed on PATH "
    "in an offline container. Run targeted tests directly with `pytest -q <test_file>`; "
    "do not run `uv run` or install packages.\n"
    "Workflow:\n"
    "1. Use search_code and read_file to locate the root cause.\n"
    "2. Use edit_file to apply a minimal fix in source code only; do not modify tests.\n"
    "3. Use run_tests with targeted pytest commands to verify your fix.\n"
    "4. Call finish with a concise summary before the step budget runs out."
)


class AgentHarness:
    def __init__(
        self,
        llm: LLMClient,
        max_steps: int = 15,
        system_prompt_suffix: str = "",
    ) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be >= 1")
        self.llm = llm
        self.max_steps = max_steps
        self.system_prompt_suffix = system_prompt_suffix.strip()

    def run(
        self,
        task: TaskSpec,
        sandbox: SandboxBackend,
        run_id: str | None = None,
    ) -> Trajectory:
        effective_run_id = run_id or uuid4().hex
        system_prompt = (
            f"{SYSTEM_PROMPT}\n{self.system_prompt_suffix}"
            if self.system_prompt_suffix
            else SYSTEM_PROMPT
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Repository: {task.repo}\n\nIssue:\n{task.issue_text}",
            },
        ]

        steps: list[StepRecord] = []
        stop_reason = StopReason.MAX_STEPS

        for step_idx in range(self.max_steps):
            start_ts = time.monotonic()
            response = self.llm.complete(messages, TOOL_SCHEMAS)
            latency_ms = max(0, int((time.monotonic() - start_ts) * 1000))

            remaining = self.max_steps - step_idx - 1
            budget_note = f"\n[step {step_idx + 1}/{self.max_steps}, {remaining} remaining]"

            if response.tool_call is None:
                tool_call = ToolCall(name="__no_tool__", arguments={})
                raw_obs = (
                    "Error: no tool call returned. "
                    "Call one of the available tools or call finish when done."
                )
                observation = f"{raw_obs}{budget_note}"
                result = ToolDispatchResult(observation=observation)
                assistant_no_tool: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.thought,
                }
                if response.reasoning_content is not None:
                    assistant_no_tool["reasoning_content"] = response.reasoning_content
                messages.append(assistant_no_tool)
                messages.append({"role": "user", "content": observation})
            else:
                tool_call = response.tool_call
                result = dispatch_tool(sandbox, tool_call)
                observation = (
                    result.observation
                    if result.finished
                    else f"{result.observation}{budget_note}"
                )
                if response.raw_tool_call is not None:
                    wire_tool_call = dict(response.raw_tool_call)
                    call_id = str(wire_tool_call.get("id") or f"call_{step_idx}")
                    wire_tool_call["id"] = call_id
                else:
                    call_id = f"call_{step_idx}"
                    wire_tool_call = {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": tool_call.name,
                            "arguments": json.dumps(tool_call.arguments, sort_keys=True),
                        },
                    }
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.thought,
                    "tool_calls": [wire_tool_call],
                }
                if response.reasoning_content is not None:
                    assistant_msg["reasoning_content"] = response.reasoning_content
                messages.append(assistant_msg)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": tool_call.name,
                        "content": observation,
                    }
                )

            recorded_thought = (
                response.thought.strip()
                or (response.reasoning_content.strip() if response.reasoning_content else "")
            )
            steps.append(
                StepRecord(
                    step_index=step_idx,
                    thought=recorded_thought,
                    tool_call=tool_call,
                    observation=observation,
                    truncated=result.truncated,
                    exit_code=result.exit_code,
                    latency_ms=latency_ms,
                    prompt_tokens=response.prompt_tokens,
                    completion_tokens=response.completion_tokens,
                )
            )

            if result.finished:
                stop_reason = StopReason.FINISHED
                break

        final_patch = sandbox.get_diff()
        total_tokens = sum(step.prompt_tokens + step.completion_tokens for step in steps)
        total_latency_ms = sum(step.latency_ms for step in steps)

        return Trajectory(
            run_id=effective_run_id,
            task_id=task.task_id,
            split=task.split,
            model_version=self.llm.model_version,
            harness_version=HARNESS_VERSION,
            steps=steps,
            final_patch=final_patch,
            stop_reason=stop_reason,
            total_tokens=total_tokens,
            total_latency_ms=total_latency_ms,
        )


def save_trajectory_jsonl(trajectory: Trajectory, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(trajectory.model_dump_json() + "\n")


def load_trajectories_jsonl(path: Path) -> list[Trajectory]:
    trajectories: list[Trajectory] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                trajectories.append(Trajectory.model_validate_json(stripped))
    return trajectories
