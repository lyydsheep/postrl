from __future__ import annotations

import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from postrl.schemas.task import TaskManifest
from postrl.schemas.trajectory import Trajectory


@dataclass(frozen=True)
class RunMetrics:
    model_version: str
    harness_version: str
    split_total: int
    completed: int
    errored: int
    resolved: int
    resolve_rate: float
    patch_applied: int
    regression_tasks: int
    avg_steps: float
    avg_tokens: float
    stop_reasons: dict[str, int]


@dataclass(frozen=True)
class BlindComparison:
    v0: RunMetrics
    v1: RunMetrics
    per_repo: list[tuple[str, int, int, int]]
    newly_fixed: list[str]
    regressed: list[str]
    both_resolved: list[str]
    both_failed: list[str]


def _index_latest_by_task(trajectories: list[Trajectory]) -> dict[str, Trajectory]:
    latest: dict[str, Trajectory] = {}
    for traj in trajectories:
        latest[traj.task_id] = traj
    return latest


def _summarize_run(
    trajs: list[Trajectory],
    *,
    split_total: int,
    fallback_model: str = "unknown",
) -> RunMetrics:
    completed = len(trajs)
    denom = split_total if split_total > 0 else completed
    resolved = sum(1 for t in trajs if t.outcome and t.outcome.resolved)
    patch_applied = sum(1 for t in trajs if t.outcome and t.outcome.patch_applied)
    regression_tasks = sum(1 for t in trajs if t.outcome and t.outcome.regression_count > 0)
    avg_steps = (sum(len(t.steps) for t in trajs) / completed) if completed else 0.0
    avg_tokens = (sum(t.total_tokens for t in trajs) / completed) if completed else 0.0
    stops = dict(sorted(Counter(t.stop_reason.value for t in trajs).items()))
    model_version = trajs[0].model_version if trajs else fallback_model
    harness_version = trajs[0].harness_version if trajs else "unknown"
    return RunMetrics(
        model_version=model_version,
        harness_version=harness_version,
        split_total=denom,
        completed=completed,
        errored=max(0, denom - completed),
        resolved=resolved,
        resolve_rate=(resolved / denom) if denom else 0.0,
        patch_applied=patch_applied,
        regression_tasks=regression_tasks,
        avg_steps=avg_steps,
        avg_tokens=avg_tokens,
        stop_reasons=stops,
    )


def archive_eval_artifacts(
    trajectories: list[Trajectory],
    archive_root: Path,
    model_slug: str,
) -> dict[str, tuple[str | None, str | None]]:
    """Copy per-task candidate.patch and test.log into a traceable archive directory.

    Returns mapping ``task_id -> (relative_patch_path, relative_log_path)`` relative to
    ``archive_root.parent``.
    """
    target_base = archive_root / model_slug
    target_base.mkdir(parents=True, exist_ok=True)
    rel_map: dict[str, tuple[str | None, str | None]] = {}
    for traj in trajectories:
        task_dir = target_base / traj.task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        patch_rel: str | None = None
        log_rel: str | None = None
        outcome = traj.outcome

        src_patch = Path(outcome.patch_path) if (outcome and outcome.patch_path) else None
        dst_patch = task_dir / "candidate.patch"
        if src_patch and src_patch.exists():
            shutil.copy2(src_patch, dst_patch)
            patch_rel = dst_patch.relative_to(archive_root.parent).as_posix()
        elif traj.final_patch:
            dst_patch.write_text(traj.final_patch, encoding="utf-8")
            patch_rel = dst_patch.relative_to(archive_root.parent).as_posix()

        src_log = Path(outcome.test_log_path) if (outcome and outcome.test_log_path) else None
        dst_log = task_dir / "test.log"
        if src_log and src_log.exists():
            shutil.copy2(src_log, dst_log)
            log_rel = dst_log.relative_to(archive_root.parent).as_posix()

        rel_map[traj.task_id] = (patch_rel, log_rel)
    return rel_map


def compare_blind_runs(
    manifest: TaskManifest,
    v0_trajectories: list[Trajectory],
    v1_trajectories: list[Trajectory],
) -> BlindComparison:
    blind_tasks = [t for t in manifest.tasks if t.split == "blind_test"]
    v0_by_id = _index_latest_by_task(v0_trajectories)
    v1_by_id = _index_latest_by_task(v1_trajectories)

    v0_ordered = [v0_by_id[t.task_id] for t in blind_tasks if t.task_id in v0_by_id]
    v1_ordered = [v1_by_id[t.task_id] for t in blind_tasks if t.task_id in v1_by_id]

    newly_fixed: list[str] = []
    regressed: list[str] = []
    both_resolved: list[str] = []
    both_failed: list[str] = []
    repo_stats: dict[str, list[int]] = {}

    for task in blind_tasks:
        tid = task.task_id
        t0 = v0_by_id.get(tid)
        t1 = v1_by_id.get(tid)
        r0 = bool(t0 and t0.outcome and t0.outcome.resolved)
        r1 = bool(t1 and t1.outcome and t1.outcome.resolved)
        bucket = repo_stats.setdefault(task.repo, [0, 0, 0])
        bucket[0] += 1
        bucket[1] += int(r0)
        bucket[2] += int(r1)
        if r0 and r1:
            both_resolved.append(tid)
        elif (not r0) and r1:
            newly_fixed.append(tid)
        elif r0 and (not r1):
            regressed.append(tid)
        else:
            both_failed.append(tid)

    per_repo = [(repo, vals[0], vals[1], vals[2]) for repo, vals in sorted(repo_stats.items())]
    return BlindComparison(
        v0=_summarize_run(v0_ordered, split_total=len(blind_tasks), fallback_model="v0"),
        v1=_summarize_run(v1_ordered, split_total=len(blind_tasks), fallback_model="v1"),
        per_repo=per_repo,
        newly_fixed=newly_fixed,
        regressed=regressed,
        both_resolved=both_resolved,
        both_failed=both_failed,
    )


def render_blind_eval_report_md(
    manifest: TaskManifest,
    v0_trajectories: list[Trajectory],
    v1_trajectories: list[Trajectory],
    *,
    v0_artifacts: dict[str, tuple[str | None, str | None]] | None = None,
    v1_artifacts: dict[str, tuple[str | None, str | None]] | None = None,
    training_summary: dict[str, object] | None = None,
) -> str:
    cmp = compare_blind_runs(manifest, v0_trajectories, v1_trajectories)
    v0_by_id = _index_latest_by_task(v0_trajectories)
    v1_by_id = _index_latest_by_task(v1_trajectories)
    blind_tasks = [t for t in manifest.tasks if t.split == "blind_test"]

    delta_resolved = cmp.v1.resolved - cmp.v0.resolved
    delta_pp = (cmp.v1.resolve_rate - cmp.v0.resolve_rate) * 100.0
    delta_sign = "+" if delta_resolved >= 0 else ""

    v0_pct = cmp.v0.resolve_rate * 100.0
    v1_pct = cmp.v1.resolve_rate * 100.0
    d_patch = cmp.v1.patch_applied - cmp.v0.patch_applied
    d_reg = cmp.v1.regression_tasks - cmp.v0.regression_tasks
    d_steps = cmp.v1.avg_steps - cmp.v0.avg_steps
    d_tokens = cmp.v1.avg_tokens - cmp.v0.avg_tokens

    lines = [
        "# Blind Test Evaluation Report (`v0` vs `v1`)",
        "",
        "## Summary",
        "",
        (
            f"- **Blind split size**: `{len(blind_tasks)}` tasks across "
            f"`{len(cmp.per_repo)}` unseen repositories."
        ),
        (
            f"- **Harness version**: `v0={cmp.v0.harness_version}`, "
            f"`v1={cmp.v1.harness_version}` (frozen identical)."
        ),
        (
            f"- **Baseline (`{cmp.v0.model_version}`)**: "
            f"`{cmp.v0.resolved}/{cmp.v0.split_total}` (`{v0_pct:.1f}%`; "
            f"{cmp.v0.completed} completed, {cmp.v0.errored} context/timeout errors)."
        ),
        (
            f"- **Post-trained (`{cmp.v1.model_version}`)**: "
            f"`{cmp.v1.resolved}/{cmp.v1.split_total}` (`{v1_pct:.1f}%`; "
            f"{cmp.v1.completed} completed, {cmp.v1.errored} context/timeout errors)."
        ),
        (
            f"- **Net delta**: `{delta_sign}{delta_resolved}` tasks "
            f"(`{delta_sign}{delta_pp:.1f}` percentage points) — "
            f"`{len(cmp.newly_fixed)}` newly fixed, `{len(cmp.regressed)}` regressed."
        ),
        "",
        "## Overall Metrics",
        "",
        "| Metric | `v0` Baseline | `v1` SFT | Delta |",
        "| :--- | :---: | :---: | :---: |",
        (
            f"| Resolved (full blind split) | "
            f"{cmp.v0.resolved}/{cmp.v0.split_total} ({v0_pct:.1f}%) | "
            f"{cmp.v1.resolved}/{cmp.v1.split_total} ({v1_pct:.1f}%) | "
            f"{delta_sign}{delta_pp:.1f} pp |"
        ),
        (
            f"| Completed without API/context error | "
            f"{cmp.v0.completed}/{cmp.v0.split_total} | "
            f"{cmp.v1.completed}/{cmp.v1.split_total} | "
            f"{cmp.v1.completed - cmp.v0.completed:+d} |"
        ),
        (
            f"| Patch applied | {cmp.v0.patch_applied}/{cmp.v0.completed} | "
            f"{cmp.v1.patch_applied}/{cmp.v1.completed} | {d_patch:+d} |"
        ),
        (
            f"| Tasks with P2P regressions | {cmp.v0.regression_tasks} | "
            f"{cmp.v1.regression_tasks} | {d_reg:+d} |"
        ),
        (
            f"| Avg steps / task | {cmp.v0.avg_steps:.1f} | "
            f"{cmp.v1.avg_steps:.1f} | {d_steps:+.1f} |"
        ),
        (
            f"| Avg tokens / task | {cmp.v0.avg_tokens:.0f} | "
            f"{cmp.v1.avg_tokens:.0f} | {d_tokens:+.0f} |"
        ),
        f"| Stop reasons | `{cmp.v0.stop_reasons}` | `{cmp.v1.stop_reasons}` | — |",
        "",
        "## Per-Repository Breakdown",
        "",
        "| Repository | Tasks | `v0` Resolved | `v1` Resolved | Delta |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for repo, count, r0, r1 in cmp.per_repo:
        p0 = (r0 / count * 100.0) if count else 0.0
        p1 = (r1 / count * 100.0) if count else 0.0
        lines.append(
            f"| `{repo}` | {count} | {r0}/{count} ({p0:.1f}%) | "
            f"{r1}/{count} ({p1:.1f}%) | {r1 - r0:+d} ({p1 - p0:+.1f} pp) |"
        )

    lines.extend(
        [
            "",
            "## Task-Level Diffs",
            "",
            f"- **Newly fixed in `v1` ({len(cmp.newly_fixed)})**: "
            + (", ".join(f"`{t}`" for t in cmp.newly_fixed) if cmp.newly_fixed else "None"),
            f"- **Regressed in `v1` ({len(cmp.regressed)})**: "
            + (", ".join(f"`{t}`" for t in cmp.regressed) if cmp.regressed else "None"),
            f"- **Resolved by both ({len(cmp.both_resolved)})**: "
            + (", ".join(f"`{t}`" for t in cmp.both_resolved) if cmp.both_resolved else "None"),
        ]
    )

    if training_summary:
        sha = str(training_summary.get("dataset_sha256", ""))[:16]
        examples = training_summary.get("examples", "?")
        lora_r = training_summary.get("lora_rank")
        lora_a = training_summary.get("lora_alpha")
        lr = training_summary.get("learning_rate") or training_summary.get("lr")
        epochs = training_summary.get("epochs")
        loss = training_summary.get("train_loss")
        elapsed = training_summary.get("elapsed_sec")
        lines.extend(
            [
                "",
                "## Training Run Provenance (`v1`)",
                "",
                f"- **Base model**: `{training_summary.get('base_model', 'unknown')}`",
                f"- **Dataset SHA256**: `{sha}` (`{examples}` examples)",
                f"- **LoRA config**: `r={lora_r}`, `alpha={lora_a}`, `lr={lr}`, `epochs={epochs}`",
                f"- **Final train loss**: `{loss}` in `{elapsed}s`",
            ]
        )

    lines.extend(
        [
            "",
            "## Traceable Per-Task Results",
            "",
            (
                "| Task ID | Repo | `v0` | `v1` | `v0` Steps / Stop | "
                "`v1` Steps / Stop | `v0` Evidence | `v1` Evidence |"
            ),
            "| :--- | :--- | :---: | :---: | :--- | :--- | :--- | :--- |",
        ]
    )

    def _fmt_status(traj: Trajectory | None) -> str:
        if traj is None or traj.outcome is None:
            return "MISSING"
        o = traj.outcome
        tag = "PASS" if o.resolved else "FAIL"
        return f"{tag} ({o.f2p_passed}/{o.f2p_total} F2P, {o.p2p_passed}/{o.p2p_total} P2P)"

    def _fmt_links(tid: str, art_map: dict[str, tuple[str | None, str | None]] | None) -> str:
        if not art_map or tid not in art_map:
            return "—"
        patch_rel, log_rel = art_map[tid]
        parts: list[str] = []
        if patch_rel:
            parts.append(f"[patch]({patch_rel})")
        if log_rel:
            parts.append(f"[log]({log_rel})")
        return " / ".join(parts) if parts else "—"

    for task in blind_tasks:
        t0 = v0_by_id.get(task.task_id)
        t1 = v1_by_id.get(task.task_id)
        s0 = f"{len(t0.steps)} / `{t0.stop_reason.value}`" if t0 else "—"
        s1 = f"{len(t1.steps)} / `{t1.stop_reason.value}`" if t1 else "—"
        e0 = _fmt_links(task.task_id, v0_artifacts)
        e1 = _fmt_links(task.task_id, v1_artifacts)
        lines.append(
            f"| `{task.task_id}` | `{task.repo}` | {_fmt_status(t0)} | {_fmt_status(t1)} | "
            f"{s0} | {s1} | {e0} | {e1} |"
        )

    lines.append("")
    return "\n".join(lines)
