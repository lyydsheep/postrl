from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from postrl.schemas.task import NonEmptyStr, Split


class StopReason(StrEnum):
    FINISHED = "finished"
    MAX_STEPS = "max_steps"
    TIMEOUT = "timeout"
    ERROR = "error"


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonEmptyStr
    arguments: dict[str, Any] = Field(default_factory=dict)


class StepRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_index: int = Field(ge=0)
    thought: str = ""
    tool_call: ToolCall
    observation: str
    truncated: bool = False
    exit_code: int | None = None
    latency_ms: int = Field(ge=0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    mask_loss: bool = False


class EvalOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolved: bool
    patch_applied: bool
    f2p_passed: int = Field(ge=0)
    f2p_total: int = Field(ge=1)
    p2p_passed: int = Field(default=0, ge=0)
    p2p_total: int = Field(default=0, ge=0)
    regression_count: int = Field(default=0, ge=0)
    patch_path: str | None = None
    test_log_path: str | None = None

    @model_validator(mode="after")
    def _validate_outcome_invariants(self) -> Self:
        if self.f2p_passed > self.f2p_total:
            raise ValueError("f2p_passed cannot exceed f2p_total")
        if self.p2p_passed > self.p2p_total:
            raise ValueError("p2p_passed cannot exceed p2p_total")
        if self.resolved:
            if not self.patch_applied:
                raise ValueError("resolved=True requires patch_applied=True")
            if self.f2p_passed != self.f2p_total:
                raise ValueError("resolved=True requires f2p_passed == f2p_total")
            if self.p2p_passed != self.p2p_total:
                raise ValueError("resolved=True requires p2p_passed == p2p_total")
            if self.regression_count != 0:
                raise ValueError("resolved=True requires regression_count == 0")
        return self


class Trajectory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: NonEmptyStr
    task_id: NonEmptyStr
    split: Split
    model_version: NonEmptyStr
    harness_version: NonEmptyStr
    steps: list[StepRecord] = Field(default_factory=list)
    final_patch: str = ""
    stop_reason: StopReason
    outcome: EvalOutcome | None = None
    total_tokens: int = Field(default=0, ge=0)
    total_latency_ms: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def _validate_step_sequence(self) -> Self:
        for expected, step in enumerate(self.steps):
            if step.step_index != expected:
                raise ValueError(
                    f"steps must have sequential step_index 0..{len(self.steps) - 1}, "
                    f"got {step.step_index} at position {expected}"
                )
        return self
