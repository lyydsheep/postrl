from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from postrl.agent import AgentHarness, OpenAICompatibleClient, save_trajectory_jsonl
from postrl.benchmarks import verify_manifest
from postrl.evaluation import evaluate_patch
from postrl.sandbox import DockerSandbox, SandboxConfig
from postrl.schemas import TaskSpec, Trajectory, load_manifest_yaml


def _filter_tasks(tasks: list[TaskSpec], split: str) -> list[TaskSpec]:
    if split == "all":
        return tasks
    return [t for t in tasks if t.split == split]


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
    tasks = _filter_tasks(manifest.tasks, args.split)
    if not tasks:
        print(f"No tasks matched split={args.split!r}.", file=sys.stderr)
        return 1

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    trajectories_path = output_dir / "trajectories.jsonl"

    client = OpenAICompatibleClient(
        model=args.model,
        api_key=api_key,
        base_url=args.base_url,
        temperature=args.temperature,
        model_version=args.model_version or args.model,
        reasoning_effort=args.reasoning_effort,
    )
    harness = AgentHarness(llm=client, max_steps=args.max_steps)

    summary_rows: list[dict[str, Any]] = []
    for task in tasks:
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
        save_trajectory_jsonl(completed, trajectories_path)

        summary_rows.append(
            {
                "task_id": task.task_id,
                "split": task.split,
                "run_id": completed.run_id,
                "model_version": completed.model_version,
                "harness_version": completed.harness_version,
                "steps": len(completed.steps),
                "stop_reason": completed.stop_reason.value,
                "resolved": outcome.resolved,
                "patch_applied": outcome.patch_applied,
                "f2p": f"{outcome.f2p_passed}/{outcome.f2p_total}",
                "p2p": f"{outcome.p2p_passed}/{outcome.p2p_total}",
                "regression_count": outcome.regression_count,
                "total_tokens": completed.total_tokens,
                "patch_path": outcome.patch_path,
                "test_log_path": outcome.test_log_path,
            }
        )
        print(
            f"{task.task_id}: resolved={outcome.resolved} steps={len(completed.steps)} "
            f"f2p={outcome.f2p_passed}/{outcome.f2p_total} "
            f"p2p={outcome.p2p_passed}/{outcome.p2p_total}"
        )

    resolved_count = sum(1 for row in summary_rows if row["resolved"])
    summary = {
        "manifest": str(args.manifest),
        "split": args.split,
        "model_version": client.model_version,
        "total": len(summary_rows),
        "resolved": resolved_count,
        "resolve_rate": resolved_count / len(summary_rows),
        "tasks": summary_rows,
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Summary: {resolved_count}/{len(summary_rows)} resolved -> {summary_path}")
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
    p_run.add_argument("--max-steps", type=int, default=15)
    p_run.add_argument("--timeout", type=int, default=120)
    p_run.add_argument("--output-dir", default="runs/mvp", help="Directory for traces and reports.")
    p_run.set_defaults(func=_cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
