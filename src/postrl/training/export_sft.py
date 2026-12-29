from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from postrl.agent.harness import SYSTEM_PROMPT
from postrl.agent.tools import TOOL_SCHEMAS
from postrl.sandbox.base import truncate_output
from postrl.schemas.review import ReviewRecord, is_eligible_for_sft
from postrl.schemas.task import TaskSpec
from postrl.schemas.trajectory import StopReason, Trajectory
from postrl.training.review import latest_reviews_by_run


class SFTExportStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_trajectories: int = Field(ge=0)
    exported_count: int = Field(ge=0)
    skipped_unreviewed: int = Field(ge=0)
    skipped_ineligible: int = Field(ge=0)
    skipped_unfinished: int = Field(ge=0)
    skipped_duplicate: int = Field(ge=0)
    blind_test_exported: int = Field(default=0, ge=0)
    avg_steps: float = Field(default=0.0, ge=0.0)
    avg_tokens: float = Field(default=0.0, ge=0.0)
    by_repo: dict[str, int] = Field(default_factory=dict)
    by_model: dict[str, int] = Field(default_factory=dict)
    output_sha256: str = ""


def trajectory_to_sft_example(
    trajectory: Trajectory,
    task: TaskSpec,
    *,
    max_thought_chars: int = 4000,
    max_observation_chars: int | None = None,
) -> dict[str, Any]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Repository: {task.repo}\n\nIssue:\n{task.issue_text}",
        },
    ]

    for step in trajectory.steps:
        thought = step.thought
        if len(thought) > max_thought_chars:
            thought = thought[:max_thought_chars] + "\n... [thought truncated]"

        observation = step.observation
        if max_observation_chars is not None and len(observation) > max_observation_chars:
            observation, _ = truncate_output(observation, max_observation_chars)

        if step.tool_call.name == "__no_tool__":
            messages.append({"role": "assistant", "content": thought})
            messages.append({"role": "user", "content": observation})
            continue

        call_id = f"call_{step.step_index}"
        messages.append(
            {
                "role": "assistant",
                "content": thought,
                "tool_calls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": step.tool_call.name,
                            "arguments": json.dumps(
                                step.tool_call.arguments,
                                sort_keys=True,
                                ensure_ascii=False,
                            ),
                        },
                    }
                ],
            }
        )
        messages.append(
            {
                "role": "tool",
                "tool_call_id": call_id,
                "name": step.tool_call.name,
                "content": observation,
            }
        )

    return {
        "run_id": trajectory.run_id,
        "task_id": trajectory.task_id,
        "repo": task.repo,
        "split": trajectory.split,
        "model_version": trajectory.model_version,
        "harness_version": trajectory.harness_version,
        "loss_mask_policy": "assistant_only",
        "tools": TOOL_SCHEMAS,
        "messages": messages,
    }


def export_sft_dataset(
    trajectories: list[Trajectory],
    reviews: list[ReviewRecord],
    tasks_by_id: dict[str, TaskSpec],
    output_path: Path,
    *,
    require_finished: bool = True,
    max_thought_chars: int = 4000,
    max_observation_chars: int | None = None,
) -> SFTExportStats:
    by_run = latest_reviews_by_run(reviews)
    skipped_unreviewed = 0
    skipped_ineligible = 0
    skipped_unfinished = 0
    skipped_duplicate = 0
    seen_fingerprints: set[tuple[str, str]] = set()
    exported_rows: list[dict[str, Any]] = []
    repo_counts: Counter[str] = Counter()
    model_counts: Counter[str] = Counter()
    step_totals: list[int] = []
    token_totals: list[int] = []

    for traj in trajectories:
        review = by_run.get(traj.run_id)
        if review is None:
            skipped_unreviewed += 1
            continue
        if not is_eligible_for_sft(traj, review):
            skipped_ineligible += 1
            continue
        if require_finished and traj.stop_reason is not StopReason.FINISHED:
            skipped_unfinished += 1
            continue
        task = tasks_by_id.get(traj.task_id)
        if task is None or task.split != "train":
            skipped_ineligible += 1
            continue

        patch_hash = hashlib.sha256(traj.final_patch.encode("utf-8")).hexdigest()
        fingerprint = (traj.task_id, patch_hash)
        if fingerprint in seen_fingerprints:
            skipped_duplicate += 1
            continue
        seen_fingerprints.add(fingerprint)

        exported_rows.append(
            trajectory_to_sft_example(
                traj,
                task,
                max_thought_chars=max_thought_chars,
                max_observation_chars=max_observation_chars,
            )
        )
        repo_counts[task.repo] += 1
        model_counts[traj.model_version] += 1
        step_totals.append(len(traj.steps))
        token_totals.append(traj.total_tokens)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        for row in exported_rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    output_sha256 = hashlib.sha256(output_path.read_bytes()).hexdigest()
    exported_count = len(exported_rows)
    return SFTExportStats(
        total_trajectories=len(trajectories),
        exported_count=exported_count,
        skipped_unreviewed=skipped_unreviewed,
        skipped_ineligible=skipped_ineligible,
        skipped_unfinished=skipped_unfinished,
        skipped_duplicate=skipped_duplicate,
        blind_test_exported=0,
        avg_steps=round(sum(step_totals) / exported_count, 2) if exported_count else 0.0,
        avg_tokens=round(sum(token_totals) / exported_count, 1) if exported_count else 0.0,
        by_repo=dict(sorted(repo_counts.items())),
        by_model=dict(sorted(model_counts.items())),
        output_sha256=output_sha256,
    )


def render_data_card_md(stats: SFTExportStats, output_path: Path) -> str:
    lines = [
        "# SFT training data card",
        "",
        f"- Output file: `{output_path}`",
        f"- SHA256: `{stats.output_sha256}`",
        "- Admission gate: `is_eligible_for_sft` (train split, test-verified `resolved=True`, "
        "human `approved_for_sft`, zero regressions)",
        "- Loss masking: assistant tokens only (`tool` and `user` observations masked)",
        "",
        "## Volume and filtering",
        "",
        "| Metric | Count |",
        "| :--- | ---: |",
        f"| Input trajectories | {stats.total_trajectories} |",
        f"| Exported SFT examples | {stats.exported_count} |",
        f"| Blind test examples exported | {stats.blind_test_exported} |",
        f"| Skipped (unreviewed) | {stats.skipped_unreviewed} |",
        f"| Skipped (ineligible / failed / rejected) | {stats.skipped_ineligible} |",
        f"| Skipped (unfinished max_steps) | {stats.skipped_unfinished} |",
        f"| Skipped (duplicate patch) | {stats.skipped_duplicate} |",
        f"| Average steps per trace | {stats.avg_steps:.2f} |",
        f"| Average tokens per trace | {stats.avg_tokens:.1f} |",
        "",
        "## Breakdown by repository",
        "",
        "| Repository | Examples |",
        "| :--- | ---: |",
    ]
    if stats.by_repo:
        for repo, count in stats.by_repo.items():
            lines.append(f"| `{repo}` | {count} |")
    else:
        lines.append("| none | 0 |")

    lines.extend(
        [
            "",
            "## Breakdown by trajectory source model",
            "",
            "| Model version | Examples |",
            "| :--- | ---: |",
        ]
    )
    if stats.by_model:
        for model, count in stats.by_model.items():
            lines.append(f"| `{model}` | {count} |")
    else:
        lines.append("| none | 0 |")

    lines.append("")
    return "\n".join(lines)
