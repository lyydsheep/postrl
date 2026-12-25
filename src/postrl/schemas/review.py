from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from postrl.schemas.task import NonEmptyStr, Split
from postrl.schemas.trajectory import Trajectory


class FailureCategory(StrEnum):
    LOCALIZATION_ERROR = "localization_error"
    EDIT_FORMAT_ERROR = "edit_format_error"
    LOGIC_ERROR = "logic_error"
    REGRESSION = "regression"
    LOOP_OR_BUDGET = "loop_or_budget"
    TEST_HACKING = "test_hacking"
    ENV_OR_TIMEOUT = "env_or_timeout"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED_FOR_SFT = "approved_for_sft"
    REGRESSION_ONLY = "regression_only"
    REJECTED = "rejected"


class ReviewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: NonEmptyStr
    task_id: NonEmptyStr
    split: Split
    status: ReviewStatus = ReviewStatus.PENDING
    failure_categories: list[FailureCategory] = Field(default_factory=list)
    reviewer: str | None = None
    notes: str = ""
    reviewed_at: datetime | None = None

    @model_validator(mode="after")
    def _validate_review_invariants(self) -> Self:
        if self.status == ReviewStatus.APPROVED_FOR_SFT:
            if self.split == "blind_test":
                raise ValueError("blind_test records cannot be approved_for_sft")
            if self.reviewer is None or not self.reviewer.strip():
                raise ValueError("approved_for_sft requires a non-empty reviewer")
            if self.failure_categories:
                raise ValueError("approved_for_sft cannot have failure_categories")
        return self


def is_eligible_for_sft(trajectory: Trajectory, review: ReviewRecord) -> bool:
    return (
        trajectory.run_id == review.run_id
        and trajectory.task_id == review.task_id
        and trajectory.split == "train"
        and review.split == "train"
        and trajectory.outcome is not None
        and trajectory.outcome.resolved is True
        and review.status == ReviewStatus.APPROVED_FOR_SFT
    )
