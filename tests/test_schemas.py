from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from postrl.schemas import (
    EvalOutcome,
    FailureCategory,
    ReviewRecord,
    ReviewStatus,
    StepRecord,
    StopReason,
    TaskManifest,
    TaskSpec,
    ToolCall,
    Trajectory,
    is_eligible_for_sft,
    load_manifest_yaml,
)

VALID_SHA = "a" * 40


def _task_dict(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "task_id": "click-001",
        "repo": "pallets/click",
        "repo_url": "https://github.com/pallets/click",
        "license": "BSD-3-Clause",
        "source": "real_pr",
        "base_commit": VALID_SHA,
        "env_image": "postrl/click:py311",
        "test_cmd": "pytest -q",
        "issue_text": "Fix option parsing edge case.",
        "test_patch": "diff --git a/tests/test_a.py b/tests/test_a.py\n",
        "gold_patch": "diff --git a/src/click/core.py b/src/click/core.py\n",
        "fail_to_pass": ["tests/test_a.py::test_edge_case"],
        "pass_to_pass": ["tests/test_a.py::test_existing"],
        "split": "train",
    }
    data.update(overrides)
    return data


def _step(index: int) -> StepRecord:
    return StepRecord(
        step_index=index,
        thought=f"inspect step {index}",
        tool_call=ToolCall(name="run_cmd", arguments={"cmd": "pytest -q"}),
        observation="1 failed",
        exit_code=1,
        latency_ms=120,
        prompt_tokens=100,
        completion_tokens=20,
    )


def _trajectory(**overrides: Any) -> Trajectory:
    data: dict[str, Any] = {
        "run_id": "run-001",
        "task_id": "click-001",
        "split": "train",
        "model_version": "qwen2.5-coder-7b-base",
        "harness_version": "0.1.0",
        "steps": [_step(0), _step(1)],
        "final_patch": "diff --git a/a.py b/a.py\n",
        "stop_reason": StopReason.FINISHED,
        "outcome": EvalOutcome(
            resolved=True,
            patch_applied=True,
            f2p_passed=2,
            f2p_total=2,
            p2p_passed=5,
            p2p_total=5,
            regression_count=0,
        ),
        "total_tokens": 240,
        "total_latency_ms": 240,
        "created_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    data.update(overrides)
    return Trajectory(**data)


def test_load_manifest_yaml_valid(tmp_path: Path) -> None:
    manifest_path = tmp_path / "tasks.yaml"
    payload = {
        "version": "1",
        "tasks": [
            _task_dict(task_id="click-001", split="train"),
            _task_dict(task_id="click-002", split="blind_test", source="synthetic"),
        ],
    }
    manifest_path.write_text(yaml.safe_dump(payload), encoding="utf-8")

    manifest = load_manifest_yaml(manifest_path)

    assert manifest.version == "1"
    assert [t.task_id for t in manifest.tasks] == ["click-001", "click-002"]
    assert manifest.tasks[1].source == "synthetic"


def test_load_manifest_yaml_rejects_duplicate_task_ids(tmp_path: Path) -> None:
    manifest_path = tmp_path / "dup.yaml"
    payload = {
        "version": "1",
        "tasks": [
            _task_dict(task_id="click-001"),
            _task_dict(task_id="click-001", split="blind_test"),
        ],
    }
    manifest_path.write_text(yaml.safe_dump(payload), encoding="utf-8")

    with pytest.raises(ValidationError, match="duplicate task_id"):
        load_manifest_yaml(manifest_path)


@pytest.mark.parametrize(
    "bad_sha",
    [
        "",
        "abc123",
        "A" * 40,
        "g" * 40,
        "a" * 39,
        "a" * 41,
        f"{'a' * 40}\n",
    ],
)
def test_task_spec_rejects_invalid_base_commit(bad_sha: str) -> None:
    with pytest.raises(ValidationError):
        TaskSpec(**_task_dict(base_commit=bad_sha))


def test_task_spec_and_manifest_forbid_extra_fields() -> None:
    with pytest.raises(ValidationError):
        TaskSpec(**_task_dict(unexpected="nope"))

    with pytest.raises(ValidationError):
        TaskManifest(tasks=[TaskSpec(**_task_dict())], extra_field="nope")  # type: ignore[call-arg]


def test_task_spec_rejects_empty_required_fields() -> None:
    with pytest.raises(ValidationError):
        TaskSpec(**_task_dict(task_id="   "))

    with pytest.raises(ValidationError):
        TaskSpec(**_task_dict(fail_to_pass=[]))

    with pytest.raises(ValidationError):
        TaskSpec(**_task_dict(fail_to_pass=[""]))


def test_eval_outcome_invariants() -> None:
    resolved = EvalOutcome(
        resolved=True,
        patch_applied=True,
        f2p_passed=3,
        f2p_total=3,
        p2p_passed=10,
        p2p_total=10,
        regression_count=0,
    )
    assert resolved.resolved is True

    unresolved = EvalOutcome(
        resolved=False,
        patch_applied=False,
        f2p_passed=0,
        f2p_total=2,
        regression_count=1,
    )
    assert unresolved.resolved is False

    with pytest.raises(ValidationError):
        EvalOutcome(
            resolved=True,
            patch_applied=True,
            f2p_passed=1,
            f2p_total=2,
        )

    with pytest.raises(ValidationError):
        EvalOutcome(
            resolved=True,
            patch_applied=False,
            f2p_passed=2,
            f2p_total=2,
        )

    with pytest.raises(ValidationError):
        EvalOutcome(
            resolved=True,
            patch_applied=True,
            f2p_passed=2,
            f2p_total=2,
            p2p_passed=4,
            p2p_total=5,
            regression_count=0,
        )

    with pytest.raises(ValidationError):
        EvalOutcome(
            resolved=True,
            patch_applied=True,
            f2p_passed=2,
            f2p_total=2,
            regression_count=1,
        )

    with pytest.raises(ValidationError):
        EvalOutcome(
            resolved=False,
            patch_applied=True,
            f2p_passed=3,
            f2p_total=2,
        )

    with pytest.raises(ValidationError):
        EvalOutcome(
            resolved=False,
            patch_applied=True,
            f2p_passed=0,
            f2p_total=1,
            p2p_passed=2,
            p2p_total=1,
        )

    with pytest.raises(ValidationError):
        EvalOutcome(
            resolved=False,
            patch_applied=True,
            f2p_passed=0,
            f2p_total=0,
        )


def test_trajectory_json_round_trip() -> None:
    traj = _trajectory()
    raw = traj.model_dump_json()
    restored = Trajectory.model_validate_json(raw)

    assert restored == traj


def test_trajectory_step_sequence_validation() -> None:
    empty_steps = _trajectory(steps=[])
    assert empty_steps.steps == []

    with pytest.raises(ValidationError, match="sequential step_index"):
        _trajectory(steps=[_step(1)])

    with pytest.raises(ValidationError, match="sequential step_index"):
        _trajectory(steps=[_step(0), _step(2)])

    with pytest.raises(ValidationError, match="sequential step_index"):
        _trajectory(steps=[_step(0), _step(0)])


def test_review_record_invariants() -> None:
    approved = ReviewRecord(
        run_id="run-001",
        task_id="click-001",
        split="train",
        status=ReviewStatus.APPROVED_FOR_SFT,
        reviewer="alice",
        reviewed_at=datetime(2026, 1, 2, tzinfo=UTC),
    )
    assert approved.status == ReviewStatus.APPROVED_FOR_SFT

    blind_regression = ReviewRecord(
        run_id="run-002",
        task_id="click-002",
        split="blind_test",
        status=ReviewStatus.REGRESSION_ONLY,
        failure_categories=[FailureCategory.REGRESSION],
        reviewer="alice",
    )
    assert blind_regression.split == "blind_test"

    with pytest.raises(ValidationError, match="blind_test"):
        ReviewRecord(
            run_id="run-002",
            task_id="click-002",
            split="blind_test",
            status=ReviewStatus.APPROVED_FOR_SFT,
            reviewer="alice",
        )

    with pytest.raises(ValidationError, match="reviewer"):
        ReviewRecord(
            run_id="run-001",
            task_id="click-001",
            split="train",
            status=ReviewStatus.APPROVED_FOR_SFT,
            reviewer=None,
        )

    with pytest.raises(ValidationError, match="reviewer"):
        ReviewRecord(
            run_id="run-001",
            task_id="click-001",
            split="train",
            status=ReviewStatus.APPROVED_FOR_SFT,
            reviewer="   ",
        )

    with pytest.raises(ValidationError, match="failure_categories"):
        ReviewRecord(
            run_id="run-001",
            task_id="click-001",
            split="train",
            status=ReviewStatus.APPROVED_FOR_SFT,
            reviewer="alice",
            failure_categories=[FailureCategory.LOGIC_ERROR],
        )


def test_is_eligible_for_sft_gate() -> None:
    train_resolved = _trajectory(run_id="run-001", task_id="click-001", split="train")
    approved_review = ReviewRecord(
        run_id="run-001",
        task_id="click-001",
        split="train",
        status=ReviewStatus.APPROVED_FOR_SFT,
        reviewer="alice",
    )
    assert is_eligible_for_sft(train_resolved, approved_review) is True

    blind_traj = _trajectory(run_id="run-001", task_id="click-001", split="blind_test")
    assert is_eligible_for_sft(blind_traj, approved_review) is False

    blind_review = ReviewRecord(
        run_id="run-001",
        task_id="click-001",
        split="blind_test",
        status=ReviewStatus.REGRESSION_ONLY,
        reviewer="alice",
    )
    assert is_eligible_for_sft(blind_traj, blind_review) is False

    no_outcome = _trajectory(outcome=None)
    assert is_eligible_for_sft(no_outcome, approved_review) is False

    unresolved = _trajectory(
        outcome=EvalOutcome(resolved=False, patch_applied=True, f2p_passed=1, f2p_total=2)
    )
    assert is_eligible_for_sft(unresolved, approved_review) is False

    for status in (ReviewStatus.PENDING, ReviewStatus.REGRESSION_ONLY, ReviewStatus.REJECTED):
        review = ReviewRecord(
            run_id="run-001",
            task_id="click-001",
            split="train",
            status=status,
            reviewer="alice",
        )
        assert is_eligible_for_sft(train_resolved, review) is False

    mismatched_run = ReviewRecord(
        run_id="run-999",
        task_id="click-001",
        split="train",
        status=ReviewStatus.APPROVED_FOR_SFT,
        reviewer="alice",
    )
    assert is_eligible_for_sft(train_resolved, mismatched_run) is False

    mismatched_task = ReviewRecord(
        run_id="run-001",
        task_id="click-999",
        split="train",
        status=ReviewStatus.APPROVED_FOR_SFT,
        reviewer="alice",
    )
    assert is_eligible_for_sft(train_resolved, mismatched_task) is False
