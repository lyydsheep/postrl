from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from postrl.agent import (
    AgentHarness,
    OpenAICompatibleClient,
    load_trajectories_jsonl,
    save_trajectory_jsonl,
)
from postrl.benchmarks import (
    MineConfig,
    audit_manifest_leakage,
    mine_repo_tasks,
    render_leakage_report_md,
    save_manifest_yaml,
    verify_manifest,
    write_splits_json,
)
from postrl.evaluation import evaluate_patch
from postrl.sandbox import DockerSandbox, SandboxConfig
from postrl.schemas import (
    ReviewRecord,
    ReviewStatus,
    TaskManifest,
    TaskSpec,
    Trajectory,
    is_eligible_for_sft,
    load_manifest_yaml,
)
from postrl.training import (
    export_sft_dataset,
    load_reviews_jsonl,
    render_data_card_md,
    save_review_jsonl,
    summarize_trajectory_for_review,
)
from postrl.training.review import latest_reviews_by_run, parse_failure_categories


def _filter_tasks(
    tasks: list[TaskSpec],
    split: str,
    repo: str | None = None,
) -> list[TaskSpec]:
    filtered = tasks if split == "all" else [t for t in tasks if t.split == split]
    if repo:
        filtered = [t for t in filtered if t.repo == repo]
    return filtered


def _summary_row_from_trajectory(completed: Trajectory, repo: str = "") -> dict[str, Any]:
    outcome = completed.outcome
    return {
        "task_id": completed.task_id,
        "repo": repo,
        "split": completed.split,
        "run_id": completed.run_id,
        "model_version": completed.model_version,
        "harness_version": completed.harness_version,
        "steps": len(completed.steps),
        "stop_reason": completed.stop_reason.value,
        "resolved": bool(outcome.resolved) if outcome else False,
        "patch_applied": bool(outcome.patch_applied) if outcome else False,
        "f2p": f"{outcome.f2p_passed}/{outcome.f2p_total}" if outcome else "0/0",
        "p2p": f"{outcome.p2p_passed}/{outcome.p2p_total}" if outcome else "0/0",
        "regression_count": outcome.regression_count if outcome else 0,
        "total_tokens": completed.total_tokens,
        "patch_path": outcome.patch_path if outcome else None,
        "test_log_path": outcome.test_log_path if outcome else None,
    }


def _cmd_verify_manifest(args: argparse.Namespace) -> int:
    manifest = load_manifest_yaml(Path(args.manifest))
    artifacts_dir = Path(args.artifacts_dir) if args.artifacts_dir else None
    results = verify_manifest(
        manifest,
        DockerSandbox,
        artifacts_dir=artifacts_dir,
        timeout_sec=args.timeout,
    )
    for res in results:
        status = "PASS" if res.passed else "FAIL"
        line = (
            f"[{status}] {res.task_id} "
            f"base(f2p={res.base_outcome.f2p_passed}/{res.base_outcome.f2p_total}, "
            f"p2p={res.base_outcome.p2p_passed}/{res.base_outcome.p2p_total}) "
            f"gold(resolved={res.gold_outcome.resolved}, "
            f"f2p={res.gold_outcome.f2p_passed}/{res.gold_outcome.f2p_total}, "
            f"p2p={res.gold_outcome.p2p_passed}/{res.gold_outcome.p2p_total})"
        )
        if res.reason:
            line += f" reason={res.reason}"
        print(line)
    return 0 if all(r.passed for r in results) else 1


def _cmd_run(args: argparse.Namespace) -> int:
    api_key = os.environ.get(args.api_key_env, "")
    if not api_key:
        print(
            f"Error: environment variable {args.api_key_env} is not set.",
            file=sys.stderr,
        )
        return 2

    manifest = load_manifest_yaml(Path(args.manifest))
    tasks = _filter_tasks(manifest.tasks, args.split, repo=args.repo)
    if not tasks:
        print(f"No tasks matched split={args.split!r} repo={args.repo!r}.", file=sys.stderr)
        return 1

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    trajectories_path = output_dir / "trajectories.jsonl"

    existing_trajs: list[Trajectory] = []
    completed_ids: set[str] = set()
    if args.resume and trajectories_path.exists():
        existing_trajs = load_trajectories_jsonl(trajectories_path)
        completed_ids = {t.task_id for t in existing_trajs}

    pending_tasks = [t for t in tasks if t.task_id not in completed_ids]
    if args.limit is not None:
        pending_tasks = pending_tasks[: args.limit]

    client = OpenAICompatibleClient(
        model=args.model,
        api_key=api_key,
        base_url=args.base_url,
        temperature=args.temperature,
        model_version=args.model_version or args.model,
        reasoning_effort=args.reasoning_effort,
    )
    harness = AgentHarness(
        llm=client,
        max_steps=args.max_steps,
        system_prompt_suffix=args.system_prompt_suffix,
    )

    lock = threading.Lock()
    repo_by_task = {t.task_id: t.repo for t in manifest.tasks}
    new_trajs: list[Trajectory] = []
    errors: list[tuple[str, str]] = []

    def _run_one(task: TaskSpec) -> Trajectory:
        solve_cfg = SandboxConfig(
            image=task.env_image,
            base_commit=task.base_commit,
            default_timeout_sec=args.timeout,
        )
        with DockerSandbox() as sandbox:
            sandbox.start(solve_cfg)
            traj = harness.run(task, sandbox)

        outcome = evaluate_patch(
            task,
            traj.final_patch,
            DockerSandbox,
            artifacts_dir=output_dir / "artifacts" / task.task_id,
            timeout_sec=args.timeout,
        )
        completed = Trajectory.model_validate(
            {**traj.model_dump(), "outcome": outcome.model_dump()}
        )
        with lock:
            save_trajectory_jsonl(completed, trajectories_path)
            print(
                f"{task.task_id}: resolved={outcome.resolved} steps={len(completed.steps)} "
                f"stop={completed.stop_reason.value} "
                f"f2p={outcome.f2p_passed}/{outcome.f2p_total} "
                f"p2p={outcome.p2p_passed}/{outcome.p2p_total}",
                flush=True,
            )
        return completed

    workers = max(1, args.workers)
    if workers == 1:
        for task in pending_tasks:
            try:
                new_trajs.append(_run_one(task))
            except Exception as exc:
                errors.append((task.task_id, f"{type(exc).__name__}: {exc}"))
                print(f"[ERROR] {task.task_id}: {type(exc).__name__}: {exc}", flush=True)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            future_map = {pool.submit(_run_one, task): task for task in pending_tasks}
            for future in as_completed(future_map):
                task = future_map[future]
                try:
                    new_trajs.append(future.result())
                except Exception as exc:
                    errors.append((task.task_id, f"{type(exc).__name__}: {exc}"))
                    print(f"[ERROR] {task.task_id}: {type(exc).__name__}: {exc}", flush=True)

    all_trajs = existing_trajs + new_trajs
    summary_rows = [
        _summary_row_from_trajectory(t, repo=repo_by_task.get(t.task_id, "")) for t in all_trajs
    ]
    resolved_count = sum(1 for row in summary_rows if row["resolved"])
    summary = {
        "manifest": str(args.manifest),
        "split": args.split,
        "model_version": client.model_version,
        "total": len(summary_rows),
        "resolved": resolved_count,
        "resolve_rate": (resolved_count / len(summary_rows)) if summary_rows else 0.0,
        "errors": [{"task_id": tid, "error": err} for tid, err in errors],
        "tasks": summary_rows,
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Summary: {resolved_count}/{len(summary_rows)} resolved -> {summary_path}")
    return 0 if not errors else 1


def _cmd_mine(args: argparse.Namespace) -> int:
    output_path = Path(args.output)
    existing_tasks: list[TaskSpec] = []
    if args.append and output_path.exists():
        existing_tasks = load_manifest_yaml(output_path).tasks

    config = MineConfig(
        repo=args.repo,
        split=args.split,
        env_image=args.env_image,
        license=args.license,
        target_count=args.target_count,
        max_prs_to_scan=args.max_prs,
        max_source_files=args.max_source_files,
        max_patch_lines=args.max_patch_lines,
        max_p2p=args.max_p2p,
        timeout_sec=args.timeout,
        require_fix_keyword=args.require_fix_keyword,
        min_issue_chars=args.min_issue_chars,
    )
    mined = mine_repo_tasks(
        config,
        DockerSandbox,
        existing_task_ids={t.task_id for t in existing_tasks},
        on_progress=lambda msg: print(msg, flush=True),
    )
    all_tasks = existing_tasks + mined
    if not all_tasks:
        print("No tasks mined.", file=sys.stderr)
        return 1

    manifest = TaskManifest(version="1", tasks=all_tasks)
    save_manifest_yaml(manifest, output_path)
    print(f"Saved {len(mined)} newly mined tasks ({len(all_tasks)} total) -> {output_path}")
    return 0


def _cmd_audit_leakage(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest)
    manifest = load_manifest_yaml(manifest_path)
    report = audit_manifest_leakage(
        manifest,
        issue_threshold=args.issue_threshold,
        patch_threshold=args.patch_threshold,
    )
    md = render_leakage_report_md(report)
    if args.report_out:
        out_path = Path(args.report_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"Wrote leakage report -> {out_path}")
    if args.splits_out:
        sha = write_splits_json(manifest, manifest_path, Path(args.splits_out))
        print(f"Wrote frozen splits ({sha[:12]}) -> {args.splits_out}")

    status = "PASS" if report.passed else "FAIL"
    print(
        f"[{status}] train={report.train_count} blind_test={report.blind_test_count} "
        f"repo_overlap={len(report.repo_overlap)} commit_overlap={len(report.commit_overlap)} "
        f"file_overlap={len(report.file_overlap)} "
        f"flagged_issues={len(report.flagged_issue_pairs)} "
        f"flagged_patches={len(report.flagged_patch_pairs)}"
    )
    return 0 if report.passed else 1


def _cmd_review_traces(args: argparse.Namespace) -> int:
    trajectories = load_trajectories_jsonl(Path(args.trajectories))
    reviews_path = Path(args.reviews)
    existing = latest_reviews_by_run(load_reviews_jsonl(reviews_path))
    pending = [t for t in trajectories if t.run_id not in existing]
    if not pending:
        print("All trajectories already reviewed.")
        return 0

    for idx, traj in enumerate(pending, start=1):
        print(f"\n=== [{idx}/{len(pending)}] ===")
        print(summarize_trajectory_for_review(traj))
        prompt = "Action [a=approve_for_sft, r=regression_only, x=reject, s=skip, q=quit]: "
        choice = input(prompt).strip().lower()
        if choice == "q":
            break
        if choice == "s" or not choice:
            continue
        status_map = {
            "a": ReviewStatus.APPROVED_FOR_SFT,
            "r": ReviewStatus.REGRESSION_ONLY,
            "x": ReviewStatus.REJECTED,
        }
        status = status_map.get(choice)
        if status is None:
            print("Invalid choice; skipping.")
            continue
        categories = []
        if status is not ReviewStatus.APPROVED_FOR_SFT:
            raw_cats = input("Failure categories (comma-separated, optional): ")
            categories = parse_failure_categories(raw_cats)
        note = input("Reviewer note (optional): ").strip()
        record = ReviewRecord(
            run_id=traj.run_id,
            task_id=traj.task_id,
            split=traj.split,
            status=status,
            failure_categories=categories,
            reviewer=args.reviewer,
            notes=note,
        )
        if status is ReviewStatus.APPROVED_FOR_SFT and not is_eligible_for_sft(traj, record):
            print("Blocked by SFT gate: trajectory is not test-verified resolved=True.")
            continue
        save_review_jsonl(record, reviews_path)
        print(f"Saved review ({status.value}) -> {reviews_path}")
    return 0


def _cmd_export_sft(args: argparse.Namespace) -> int:
    manifest = load_manifest_yaml(Path(args.manifest))
    tasks_by_id = {t.task_id: t for t in manifest.tasks}
    trajectories = load_trajectories_jsonl(Path(args.trajectories))
    reviews = load_reviews_jsonl(Path(args.reviews))
    output_path = Path(args.output)
    stats = export_sft_dataset(
        trajectories,
        reviews,
        tasks_by_id,
        output_path,
        require_finished=not args.allow_unfinished,
        max_thought_chars=args.max_thought_chars,
        max_observation_chars=(
            args.max_observation_chars if args.max_observation_chars > 0 else None
        ),
    )
    if args.data_card:
        card_path = Path(args.data_card)
        card_path.parent.mkdir(parents=True, exist_ok=True)
        card_path.write_text(render_data_card_md(stats, output_path), encoding="utf-8")
        print(f"Wrote data card -> {card_path}")
    print(
        f"Exported {stats.exported_count}/{stats.total_trajectories} SFT examples "
        f"(sha256={stats.output_sha256[:12]}) -> {output_path}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="postrl", description="Code repair agent pipeline CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify-manifest", help="Run 2-phase admission verification.")
    p_verify.add_argument("manifest", help="Path to manifest YAML.")
    p_verify.add_argument("--artifacts-dir", default=None, help="Directory to store patches/logs.")
    p_verify.add_argument("--timeout", type=int, default=120, help="Per-command timeout seconds.")
    p_verify.set_defaults(func=_cmd_verify_manifest)

    p_run = sub.add_parser("run", help="Run AgentHarness and clean-container evaluator.")
    p_run.add_argument("manifest", help="Path to manifest YAML.")
    p_run.add_argument("--split", choices=["train", "blind_test", "all"], default="train")
    p_run.add_argument("--repo", default=None, help="Optional repository filter (owner/name).")
    p_run.add_argument("--limit", type=int, default=None, help="Max pending tasks to execute.")
    p_run.add_argument(
        "--resume",
        action="store_true",
        help="Skip tasks already present in output-dir/trajectories.jsonl.",
    )
    p_run.add_argument("--workers", type=int, default=1, help="Concurrent task workers.")
    p_run.add_argument("--model", required=True, help="Model name for OpenAI-compatible API.")
    p_run.add_argument("--model-version", default=None, help="Version label recorded in traces.")
    p_run.add_argument(
        "--base-url",
        default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        help="OpenAI-compatible base URL.",
    )
    p_run.add_argument("--api-key-env", default="OPENAI_API_KEY", help="Env var holding API key.")
    p_run.add_argument("--temperature", type=float, default=0.0)
    p_run.add_argument(
        "--reasoning-effort",
        default=None,
        help="Optional reasoning_effort value (e.g. low, high, max) sent to the API.",
    )
    p_run.add_argument(
        "--system-prompt-suffix",
        default="",
        help=(
            "Optional suffix appended to the system prompt "
            "(for teacher sampling only; keep empty for frozen blind eval)."
        ),
    )
    p_run.add_argument("--max-steps", type=int, default=15)
    p_run.add_argument("--timeout", type=int, default=120)
    p_run.add_argument("--output-dir", default="runs/mvp", help="Directory for traces and reports.")
    p_run.set_defaults(func=_cmd_run)

    p_mine = sub.add_parser("mine", help="Mine verified tasks from merged GitHub PRs.")
    p_mine.add_argument("--repo", required=True, help="GitHub repo (owner/name).")
    p_mine.add_argument("--split", choices=["train", "blind_test"], required=True)
    p_mine.add_argument("--env-image", required=True, help="Shared Docker environment image.")
    p_mine.add_argument("--license", default="MIT", help="Repository SPDX license.")
    p_mine.add_argument("--target-count", type=int, default=25, help="Number of tasks to collect.")
    p_mine.add_argument("--max-prs", type=int, default=150, help="Max merged PRs to scan.")
    p_mine.add_argument("--max-source-files", type=int, default=6)
    p_mine.add_argument("--max-patch-lines", type=int, default=400)
    p_mine.add_argument("--max-p2p", type=int, default=15)
    p_mine.add_argument("--timeout", type=int, default=120)
    p_mine.add_argument("--require-fix-keyword", action="store_true")
    p_mine.add_argument(
        "--min-issue-chars",
        type=int,
        default=0,
        help="Minimum character length for PR title+body issue_text.",
    )
    p_mine.add_argument("--append", action="store_true", help="Append to existing output YAML.")
    p_mine.add_argument("--output", required=True, help="Output manifest YAML path.")
    p_mine.set_defaults(func=_cmd_mine)

    p_audit = sub.add_parser("audit-leakage", help="Audit train/blind_test isolation and dupes.")
    p_audit.add_argument("manifest", help="Path to manifest YAML.")
    p_audit.add_argument("--issue-threshold", type=float, default=0.60)
    p_audit.add_argument("--patch-threshold", type=float, default=0.70)
    p_audit.add_argument("--report-out", default=None, help="Path to write Markdown report.")
    p_audit.add_argument("--splits-out", default=None, help="Path to write frozen splits.json.")
    p_audit.set_defaults(func=_cmd_audit_leakage)

    p_review = sub.add_parser("review-traces", help="Interactively review trajectories for SFT.")
    p_review.add_argument("trajectories", help="Path to trajectories.jsonl.")
    p_review.add_argument("--reviews", required=True, help="Path to reviews.jsonl.")
    p_review.add_argument("--reviewer", required=True, help="Human reviewer identifier.")
    p_review.set_defaults(func=_cmd_review_traces)

    p_export = sub.add_parser("export-sft", help="Export human-approved SFT JSONL and data card.")
    p_export.add_argument("manifest", help="Path to manifest YAML.")
    p_export.add_argument("--trajectories", required=True, help="Path to trajectories.jsonl.")
    p_export.add_argument("--reviews", required=True, help="Path to reviews.jsonl.")
    p_export.add_argument("--output", required=True, help="Output SFT JSONL path.")
    p_export.add_argument("--data-card", default=None, help="Optional Markdown data card path.")
    p_export.add_argument("--max-thought-chars", type=int, default=2000)
    p_export.add_argument(
        "--max-observation-chars",
        type=int,
        default=3000,
        help="Head+tail cap per tool observation (0 disables compression).",
    )
    p_export.add_argument("--allow-unfinished", action="store_true")
    p_export.set_defaults(func=_cmd_export_sft)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
