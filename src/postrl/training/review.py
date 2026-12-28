from __future__ import annotations

from collections import Counter
from pathlib import Path

from postrl.schemas.review import FailureCategory, ReviewRecord, ReviewStatus
from postrl.schemas.trajectory import Trajectory


def save_review_jsonl(record: ReviewRecord, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(record.model_dump_json() + "\n")


def load_reviews_jsonl(path: Path) -> list[ReviewRecord]:
    if not path.exists():
        return []
    records: list[ReviewRecord] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                records.append(ReviewRecord.model_validate_json(stripped))
    return records


def latest_reviews_by_run(records: list[ReviewRecord]) -> dict[str, ReviewRecord]:
    return {rec.run_id: rec for rec in records}


def create_pending_reviews(
    trajectories: list[Trajectory],
    existing_reviews: list[ReviewRecord],
    *,
    only_failed: bool = False,
) -> list[ReviewRecord]:
    seen_runs = set(latest_reviews_by_run(existing_reviews))
    created: list[ReviewRecord] = []
    for traj in trajectories:
        if traj.run_id in seen_runs:
            continue
        if only_failed and traj.outcome is not None and traj.outcome.resolved:
            continue
        created.append(
            ReviewRecord(
                run_id=traj.run_id,
                task_id=traj.task_id,
                split=traj.split,
                status=ReviewStatus.PENDING,
            )
        )
        seen_runs.add(traj.run_id)
    return created


def summarize_trajectory_for_review(traj: Trajectory, max_patch_lines: int = 80) -> str:
    outcome = traj.outcome
    if outcome is None:
        outcome_str = "NOT EVALUATED"
    else:
        outcome_str = (
            f"resolved={outcome.resolved} applied={outcome.patch_applied} "
            f"f2p={outcome.f2p_passed}/{outcome.f2p_total} "
            f"p2p={outcome.p2p_passed}/{outcome.p2p_total} "
            f"regressions={outcome.regression_count}"
        )
    tool_seq = " -> ".join(f"{s.step_index}:{s.tool_call.name}" for s in traj.steps)
    patch_lines = traj.final_patch.splitlines()
    if len(patch_lines) > max_patch_lines:
        patch_preview = "\n".join(patch_lines[:max_patch_lines]) + "\n... (truncated)"
    else:
        patch_preview = traj.final_patch or "(empty patch)"

    return (
        f"run_id:  {traj.run_id}\n"
        f"task_id: {traj.task_id} (split={traj.split})\n"
        f"model:   {traj.model_version} | harness={traj.harness_version}\n"
        f"result:  {outcome_str}\n"
        f"steps:   {len(traj.steps)} | stop={traj.stop_reason.value} | tokens={traj.total_tokens}\n"
        f"tools:   {tool_seq}\n"
        f"--- final_patch ---\n"
        f"{patch_preview}\n"
    )


def render_badcases_md(
    trajectories: list[Trajectory],
    reviews: list[ReviewRecord],
    *,
    title: str = "Baseline badcase analysis",
) -> str:
    by_run = latest_reviews_by_run(reviews)
    total = len(trajectories)
    resolved = sum(1 for t in trajectories if t.outcome and t.outcome.resolved)
    failed = total - resolved

    category_counts: Counter[str] = Counter()
    failed_rows: list[str] = []
    for traj in trajectories:
        if traj.outcome and traj.outcome.resolved:
            continue
        review = by_run.get(traj.run_id)
        cats = [c.value for c in review.failure_categories] if review else ["unclassified"]
        for cat in cats:
            category_counts[cat] += 1
        note = review.notes if review and review.notes else "-"
        failed_rows.append(
            f"| `{traj.task_id}` | `{traj.stop_reason.value}` | {len(traj.steps)} | "
            f"{', '.join(cats)} | {note} |"
        )

    lines = [
        f"# {title}",
        "",
        f"- Total tasks: **{total}**",
        f"- Resolved: **{resolved}** ({(resolved / total * 100.0) if total else 0.0:.1f}%)",
        f"- Failed: **{failed}**",
        "",
        "## Failure category breakdown",
        "",
        "| Category | Count |",
        "| :--- | ---: |",
    ]
    if category_counts:
        for cat, count in category_counts.most_common():
            lines.append(f"| `{cat}` | {count} |")
    else:
        lines.append("| none | 0 |")

    lines.extend(
        [
            "",
            "## Failed cases",
            "",
            "| Task | Stop reason | Steps | Categories | Note |",
            "| :--- | :--- | ---: | :--- | :--- |",
        ]
    )
    if failed_rows:
        lines.extend(failed_rows)
    else:
        lines.append("| none | - | 0 | - | - |")

    lines.append("")
    return "\n".join(lines)


def parse_failure_categories(raw: str) -> list[FailureCategory]:
    if not raw.strip():
        return []
    categories: list[FailureCategory] = []
    for token in raw.split(","):
        cleaned = token.strip()
        if cleaned:
            categories.append(FailureCategory(cleaned))
    return categories
