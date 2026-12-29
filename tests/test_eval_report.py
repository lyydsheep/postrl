from __future__ import annotations

from pathlib import Path

from postrl.evaluation import (
    archive_eval_artifacts,
    compare_blind_runs,
    render_blind_eval_report_md,
)
from postrl.schemas import EvalOutcome, StopReason, TaskManifest, TaskSpec, Trajectory


def _task(tid: str, repo: str, split: str = "blind_test") -> TaskSpec:
    return TaskSpec(
        task_id=tid,
        repo=repo,
        repo_url=f"https://github.com/{repo}",
        split=split,
        base_commit="1" * 40,
        issue_text="Fix bug",
        test_cmd="pytest -q",
        test_patch="diff --git a/t.py b/t.py",
        gold_patch="diff --git a/a.py b/a.py",
        fail_to_pass=["tests/test_a.py::test_x"],
        pass_to_pass=["tests/test_a.py::test_y"],
        env_image="postrl-env/click:v1",
        license="BSD-3-Clause",
    )


def _traj(tid: str, model: str, resolved: bool, patch_path: str | None = None) -> Trajectory:
    return Trajectory(
        run_id=f"{model}-{tid}",
        task_id=tid,
        split="blind_test",
        model_version=model,
        harness_version="0.2.0",
        steps=[],
        final_patch="diff --git a/x.py b/x.py\n" if resolved else "",
        stop_reason=StopReason.FINISHED if resolved else StopReason.MAX_STEPS,
        outcome=EvalOutcome(
            resolved=resolved,
            patch_applied=resolved,
            f2p_passed=1 if resolved else 0,
            f2p_total=1,
            p2p_passed=1,
            p2p_total=1,
            regression_count=0,
            patch_path=patch_path,
        ),
        total_tokens=1000,
    )


def test_compare_and_render_blind_report(tmp_path: Path) -> None:
    manifest = TaskManifest(
        tasks=[
            _task("click-1", "pallets/click"),
            _task("click-2", "pallets/click"),
            _task("typer-1", "fastapi/typer"),
            _task("train-1", "encode/starlette", split="train"),
        ]
    )
    src_patch = tmp_path / "src.patch"
    src_patch.write_text("diff --git a/a.py b/a.py\n", encoding="utf-8")

    v0 = [
        _traj("click-1", "qwen3.5-9b-v0", True, str(src_patch)),
        _traj("click-2", "qwen3.5-9b-v0", False),
        _traj("typer-1", "qwen3.5-9b-v0", False),
    ]
    v1 = [
        _traj("click-1", "qwen3.5-9b-v1", True, str(src_patch)),
        _traj("click-2", "qwen3.5-9b-v1", True, str(src_patch)),
        _traj("typer-1", "qwen3.5-9b-v1", False),
    ]

    cmp = compare_blind_runs(manifest, v0, v1)
    assert cmp.v0.resolved == 1
    assert cmp.v1.resolved == 2
    assert cmp.newly_fixed == ["click-2"]
    assert cmp.regressed == []
    assert cmp.both_resolved == ["click-1"]

    art_root = tmp_path / "evaluation" / "artifacts"
    v0_art = archive_eval_artifacts(v0, art_root, "v0")
    v1_art = archive_eval_artifacts(v1, art_root, "v1")
    assert v1_art["click-2"][0] == "artifacts/v1/click-2/candidate.patch"
    assert (art_root / "v1" / "click-2" / "candidate.patch").exists()

    md = render_blind_eval_report_md(
        manifest,
        v0,
        v1,
        v0_artifacts=v0_art,
        v1_artifacts=v1_art,
        training_summary={"base_model": "Qwen/Qwen3.5-9B", "examples": 39, "train_loss": 0.42},
    )
    assert "Newly fixed in `v1` (1)**: `click-2`" in md
    assert "[patch](artifacts/v1/click-2/candidate.patch)" in md
    assert "train-1" not in md
