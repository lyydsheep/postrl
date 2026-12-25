from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from postrl.evaluation.evaluator import evaluate_patch
from postrl.sandbox.base import SandboxBackend
from postrl.schemas.task import TaskManifest, TaskSpec
from postrl.schemas.trajectory import EvalOutcome


class TaskVerificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    base_outcome: EvalOutcome
    gold_outcome: EvalOutcome
    passed: bool
    reason: str = ""


def verify_task(
    task: TaskSpec,
    sandbox_factory: Callable[[], SandboxBackend],
    artifacts_dir: Path | None = None,
    timeout_sec: int = 120,
) -> TaskVerificationResult:
    base_artifacts = artifacts_dir / task.task_id / "base" if artifacts_dir else None
    gold_artifacts = artifacts_dir / task.task_id / "gold" if artifacts_dir else None

    base_outcome = evaluate_patch(
        task,
        "",
        sandbox_factory,
        artifacts_dir=base_artifacts,
        timeout_sec=timeout_sec,
    )
    gold_outcome = evaluate_patch(
        task,
        task.gold_patch,
        sandbox_factory,
        artifacts_dir=gold_artifacts,
        timeout_sec=timeout_sec,
    )

    reasons: list[str] = []
    if base_outcome.f2p_passed != 0:
        reasons.append(
            f"base passed {base_outcome.f2p_passed}/{base_outcome.f2p_total} fail_to_pass tests"
        )
    if base_outcome.p2p_passed != base_outcome.p2p_total:
        reasons.append(
            f"base passed only {base_outcome.p2p_passed}/{base_outcome.p2p_total} "
            f"pass_to_pass tests"
        )
    if not gold_outcome.resolved:
        if not gold_outcome.patch_applied:
            reasons.append("gold patch failed to apply")
        else:
            reasons.append(
                f"gold patch did not resolve task "
                f"(f2p={gold_outcome.f2p_passed}/{gold_outcome.f2p_total}, "
                f"p2p={gold_outcome.p2p_passed}/{gold_outcome.p2p_total}, "
                f"regressions={gold_outcome.regression_count})"
            )

    return TaskVerificationResult(
        task_id=task.task_id,
        base_outcome=base_outcome,
        gold_outcome=gold_outcome,
        passed=not reasons,
        reason="; ".join(reasons),
    )


def verify_manifest(
    manifest: TaskManifest,
    sandbox_factory: Callable[[], SandboxBackend],
    artifacts_dir: Path | None = None,
    timeout_sec: int = 120,
) -> list[TaskVerificationResult]:
    return [
        verify_task(
            task,
            sandbox_factory,
            artifacts_dir=artifacts_dir,
            timeout_sec=timeout_sec,
        )
        for task in manifest.tasks
    ]
