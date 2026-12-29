#!/usr/bin/env python3
"""Run a live deployment health check and inference probe against deploy/service_manifest.yaml.

Reads the active model from the manifest, checks `/v1/models`, sends a real tool-calling
inference request, optionally runs one isolated Docker sandbox task, and enqueues any
unresolved run into the human-review feedback queue (`status=pending`, never auto-trained).
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from postrl.agent import AgentHarness, OpenAICompatibleClient
from postrl.evaluation import evaluate_patch
from postrl.sandbox import DockerSandbox, SandboxConfig
from postrl.schemas import ReviewRecord, ReviewStatus, load_manifest_yaml
from postrl.training.review import save_review_jsonl


def _http_get_json(url: str, api_key: str) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {api_key}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify live postrl service manifest.")
    parser.add_argument("--deploy-manifest", default="deploy/service_manifest.yaml")
    parser.add_argument("--task-manifest", default="benchmarks/manifest.yaml")
    parser.add_argument("--task-id", default=None, help="Optional real task_id to execute.")
    parser.add_argument("--api-key-env", default="OPENAI_API_KEY")
    parser.add_argument("--max-steps", type=int, default=15)
    parser.add_argument("--output-json", required=True, help="Where to save probe evidence JSON.")
    args = parser.parse_args()

    cfg = yaml.safe_load(Path(args.deploy_manifest).read_text(encoding="utf-8"))
    base_url = str(cfg["endpoint"]["base_url"]).rstrip("/")
    active_model = str(cfg["routing"]["active_model"])
    api_key = os.environ.get(args.api_key_env, "EMPTY")

    t0 = time.monotonic()
    models_resp = _http_get_json(f"{base_url}/models", api_key)
    available_ids = [m.get("id") for m in models_resp.get("data", [])]
    if active_model not in available_ids:
        raise RuntimeError(
            f"Active model {active_model!r} not served by {base_url}; available={available_ids}"
        )

    client = OpenAICompatibleClient(
        model=active_model,
        api_key=api_key,
        base_url=base_url,
        temperature=0.0,
        model_version=active_model,
    )
    probe_tools = [
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a file in the repository.",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
        }
    ]
    probe_t0 = time.monotonic()
    probe_resp = client.complete(
        messages=[
            {
                "role": "system",
                "content": "You are a code repair agent. Always inspect relevant files first.",
            },
            {
                "role": "user",
                "content": "Inspect README.md before answering.",
            },
        ],
        tools=probe_tools,
    )
    probe_latency_ms = int((time.monotonic() - probe_t0) * 1000)

    evidence: dict[str, Any] = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "deploy_manifest": args.deploy_manifest,
        "base_url": base_url,
        "active_model": active_model,
        "available_models": available_ids,
        "health_ok": True,
        "probe_latency_ms": probe_latency_ms,
        "probe_tool_call": probe_resp.tool_call.model_dump() if probe_resp.tool_call else None,
        "probe_thought": probe_resp.thought[:300],
        "probe_prompt_tokens": probe_resp.prompt_tokens,
        "probe_completion_tokens": probe_resp.completion_tokens,
        "task_run": None,
        "enqueued_feedback": False,
    }

    if args.task_id:
        manifest = load_manifest_yaml(Path(args.task_manifest))
        matches = [t for t in manifest.tasks if t.task_id == args.task_id]
        if not matches:
            raise RuntimeError(f"Task {args.task_id!r} not found in {args.task_manifest}")
        task = matches[0]
        harness = AgentHarness(llm=client, max_steps=args.max_steps)
        solve_cfg = SandboxConfig(
            image=task.env_image,
            base_commit=task.base_commit,
            default_timeout_sec=180,
        )
        with DockerSandbox() as sandbox:
            sandbox.start(solve_cfg)
            traj = harness.run(task, sandbox)
        outcome = evaluate_patch(
            task,
            traj.final_patch,
            DockerSandbox,
            artifacts_dir=Path("runs") / "deploy_drill" / active_model / task.task_id,
            timeout_sec=180,
        )
        evidence["task_run"] = {
            "task_id": task.task_id,
            "run_id": traj.run_id,
            "model_version": traj.model_version,
            "steps": len(traj.steps),
            "stop_reason": traj.stop_reason.value,
            "resolved": outcome.resolved,
            "f2p": f"{outcome.f2p_passed}/{outcome.f2p_total}",
            "p2p": f"{outcome.p2p_passed}/{outcome.p2p_total}",
            "total_tokens": traj.total_tokens,
        }
        if not outcome.resolved:
            queue_path = Path(cfg["feedback_policy"]["queue_path"])
            queue_path.parent.mkdir(parents=True, exist_ok=True)
            rec = ReviewRecord(
                run_id=traj.run_id,
                task_id=task.task_id,
                split=task.split,
                reviewer="deploy-feedback-router",
                status=ReviewStatus.PENDING,
                failure_categories=[],
                notes=(
                    f"Auto-routed unresolved live run ({active_model}, "
                    f"stop={traj.stop_reason.value}); blocked from SFT until human review."
                ),
            )
            save_review_jsonl(rec, queue_path)
            evidence["enqueued_feedback"] = True

    evidence["total_elapsed_ms"] = int((time.monotonic() - t0) * 1000)
    out = Path(args.output_json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
