from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from postrl.agent import (
    AgentHarness,
    LLMResponse,
    ScriptedLLMClient,
    load_trajectories_jsonl,
    save_trajectory_jsonl,
)
from postrl.evaluation import evaluate_patch
from postrl.sandbox import DockerSandbox, SandboxConfig
from postrl.schemas import (
    ReviewRecord,
    ReviewStatus,
    StopReason,
    ToolCall,
    Trajectory,
    is_eligible_for_sft,
    load_manifest_yaml,
)

_MVP_MANIFEST = Path(__file__).resolve().parent.parent / "benchmarks" / "mvp_manifest.yaml"
_OLD_BLOCK = """        # Validate Host header
        host = request.headers.get("host")
        if self.settings.validate_host and not self._validate_host(host):
            return Response("Invalid Host header", status_code=421)

        # Validate Origin header
        origin = request.headers.get("origin")
        if self.settings.validate_origin and not self._validate_origin(origin):
            return Response("Invalid Origin header", status_code=403)"""

_NEW_BLOCK = """        # Validate Host header
        if self.settings.validate_host:
            hosts = request.headers.getlist("host")
            if len(hosts) > 1:
                logger.warning("Multiple Host headers in request")
                return Response("Invalid Host header", status_code=421)
            if not self._validate_host(hosts[0] if hosts else None):
                return Response("Invalid Host header", status_code=421)

        # Validate Origin header
        if self.settings.validate_origin:
            origins = request.headers.getlist("origin")
            if len(origins) > 1:
                logger.warning("Multiple Origin headers in request")
                return Response("Invalid Origin header", status_code=403)
            if not self._validate_origin(origins[0] if origins else None):
                return Response("Invalid Origin header", status_code=403)"""


def _image_available(image: str) -> bool:
    proc = subprocess.run(
        ["docker", "image", "inspect", image],
        capture_output=True,
        check=False,
    )
    return proc.returncode == 0


def test_end_to_end_mvp_solve_evaluate_and_sft_gate(tmp_path: Path) -> None:
    manifest = load_manifest_yaml(_MVP_MANIFEST)
    task = next(t for t in manifest.tasks if t.task_id == "mcp-python-sdk-4163")
    if not _image_available(task.env_image):
        pytest.skip(f"Docker image {task.env_image} not built locally")

    client = ScriptedLLMClient(
        model_version="scripted-e2e-v0",
        responses=[
            LLMResponse(
                thought="Locate validate_request in transport security middleware.",
                tool_call=ToolCall(
                    name="search_code",
                    arguments={"query": "validate_request", "path": "src/mcp/server"},
                ),
                prompt_tokens=120,
                completion_tokens=20,
            ),
            LLMResponse(
                thought="Inspect Host and Origin checks.",
                tool_call=ToolCall(
                    name="read_file",
                    arguments={
                        "path": "src/mcp/server/transport_security.py",
                        "start_line": 125,
                        "end_line": 155,
                    },
                ),
                prompt_tokens=240,
                completion_tokens=25,
            ),
            LLMResponse(
                thought="Reject duplicate Host and Origin headers using getlist.",
                tool_call=ToolCall(
                    name="edit_file",
                    arguments={
                        "path": "src/mcp/server/transport_security.py",
                        "old_text": _OLD_BLOCK,
                        "new_text": _NEW_BLOCK,
                    },
                ),
                prompt_tokens=380,
                completion_tokens=90,
            ),
            LLMResponse(
                thought="Run existing transport security tests.",
                tool_call=ToolCall(
                    name="run_tests",
                    arguments={"cmd": "pytest -q tests/server/test_transport_security.py"},
                ),
                prompt_tokens=420,
                completion_tokens=20,
            ),
            LLMResponse(
                thought="Existing tests pass; submit fix.",
                tool_call=ToolCall(
                    name="finish",
                    arguments={"summary": "Rejected duplicate Host and Origin headers."},
                ),
                prompt_tokens=460,
                completion_tokens=18,
            ),
        ],
    )

    harness = AgentHarness(llm=client, max_steps=10)
    solve_cfg = SandboxConfig(
        image=task.env_image,
        base_commit=task.base_commit,
        default_timeout_sec=120,
    )
    with DockerSandbox() as sandbox:
        sandbox.start(solve_cfg)
        traj = harness.run(task, sandbox, run_id="e2e-4163")

    assert traj.stop_reason == StopReason.FINISHED
    assert len(traj.steps) == 5
    assert "getlist" in traj.final_patch

    artifacts_dir = tmp_path / "artifacts" / task.task_id
    outcome = evaluate_patch(
        task,
        traj.final_patch,
        DockerSandbox,
        artifacts_dir=artifacts_dir,
        timeout_sec=120,
    )
    assert outcome.resolved is True
    assert outcome.patch_applied is True
    assert outcome.f2p_passed == outcome.f2p_total == 1
    assert outcome.p2p_passed == outcome.p2p_total == 3
    assert outcome.regression_count == 0
    assert outcome.patch_path is not None and Path(outcome.patch_path).exists()
    assert outcome.test_log_path is not None and Path(outcome.test_log_path).exists()

    completed = Trajectory.model_validate({**traj.model_dump(), "outcome": outcome.model_dump()})
    jsonl_path = tmp_path / "trajectories.jsonl"
    save_trajectory_jsonl(completed, jsonl_path)
    restored = load_trajectories_jsonl(jsonl_path)
    assert restored == [completed]

    pending_review = ReviewRecord(
        run_id=completed.run_id,
        task_id=completed.task_id,
        split=completed.split,
    )
    assert is_eligible_for_sft(completed, pending_review) is False

    approved_review = ReviewRecord(
        run_id=completed.run_id,
        task_id=completed.task_id,
        split=completed.split,
        status=ReviewStatus.APPROVED_FOR_SFT,
        reviewer="lyydsheep",
    )
    assert is_eligible_for_sft(completed, approved_review) is True
