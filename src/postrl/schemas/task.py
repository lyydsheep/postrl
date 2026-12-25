from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

Split = Literal["train", "blind_test"]
TaskSource = Literal["real_pr", "synthetic"]

_SHA40_RE = re.compile(r"[0-9a-f]{40}")


def _require_non_empty(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be empty or whitespace")
    return value


def _validate_sha40(value: str) -> str:
    if _SHA40_RE.fullmatch(value) is None:
        raise ValueError("must be a 40-character lowercase hex SHA")
    return value


NonEmptyStr = Annotated[str, Field(min_length=1), AfterValidator(_require_non_empty)]
CommitSha = Annotated[str, AfterValidator(_validate_sha40)]


class TaskSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: NonEmptyStr
    repo: NonEmptyStr
    repo_url: NonEmptyStr
    license: NonEmptyStr
    source: TaskSource = "real_pr"
    base_commit: CommitSha
    env_image: NonEmptyStr
    test_cmd: NonEmptyStr
    issue_text: NonEmptyStr
    test_patch: NonEmptyStr
    gold_patch: NonEmptyStr
    fail_to_pass: list[NonEmptyStr] = Field(min_length=1)
    pass_to_pass: list[NonEmptyStr] = Field(default_factory=list)
    split: Split
    created_at: datetime | None = None


class TaskManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: NonEmptyStr = "1"
    tasks: list[TaskSpec]

    @model_validator(mode="after")
    def _validate_unique_task_ids(self) -> Self:
        seen: set[str] = set()
        duplicates: list[str] = []
        for task in self.tasks:
            if task.task_id in seen:
                duplicates.append(task.task_id)
            seen.add(task.task_id)
        if duplicates:
            dup_list = ", ".join(sorted(set(duplicates)))
            raise ValueError(f"duplicate task_id(s) in manifest: {dup_list}")
        return self


def load_manifest_yaml(path: Path) -> TaskManifest:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return TaskManifest.model_validate(raw)
