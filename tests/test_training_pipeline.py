from __future__ import annotations

import json
from pathlib import Path

from postrl.schemas.review import FailureCategory, ReviewRecord, ReviewStatus
from postrl.schemas.task import TaskSpec
from postrl.schemas.trajectory import EvalOutcome, StepRecord, StopReason, ToolCall, Trajectory
from postrl.training import (
    create_pending_reviews,
    export_sft_dataset,
    load_reviews_jsonl,
    render_badcases_md,
    render_data_card_md,
    save_review_jsonl,
    summarize_trajectory_for_review,
)

SHA = "a" * 40


def _make_task(task_id: str, *, split: str = "train", repo: str = "fastapi/fastapi") -> TaskSpec:
    return TaskSpec(
        task_id=task_id,
        repo=repo,
        repo_url=f"https://github.com/{repo}",
        license="MIT",
        base_commit=SHA,
        env_image="postrl-env/fastapi:v1",
        test_cmd="pytest -v tests/test_a.py",
        issue_text="Fix bug in route handler",
        test_patch="diff --git a/tests/test_a.py b/tests/test_a.py\n",
        gold_patch="diff --git a/fastapi/a.py b/fastapi/a.py\n",
        fail_to_pass=["tests/test_a.py::test_fix"],
        pass_to_pass=["tests/test_a.py::test_keep"],
        split=split,  # type: ignore[arg-type]
    )


def _make_traj(
    run_id: str,
    task_id: str,
    *,
    split: str = "train",
    resolved: bool = True,
    stop_reason: StopReason = StopReason.FINISHED,
    final_patch: str = "diff --git a/a.py b/a.py\n+fix\n",
) -> Trajectory:
    outcome = (
        EvalOutcome(
            resolved=True,
            patch_applied=True,
            f2p_passed=1,
            f2p_total=1,
            p2p_passed=1,
            p2p_total=1,
            regression_count=0,
        )
        if resolved
        else EvalOutcome(
            resolved=False,
            patch_applied=True,
            f2p_passed=0,
            f2p_total=1,
            p2p_passed=1,
            p2p_total=1,
            regression_count=0,
        )
    )
    return Trajectory(
        run_id=run_id,
        task_id=task_id,
        split=split,  # type: ignore[arg-type]
        model_version="deepseek-flash-max-teacher",
        harness_version="0.2.0",
        steps=[
            StepRecord(
                step_index=0,
                thought="Inspect source file.",
                tool_call=ToolCall(name="read_file", arguments={"path": "fastapi/a.py"}),
                observation="1: x = 1\n[step 1/15, 14 remaining]",
                latency_ms=500,
                prompt_tokens=100,
                completion_tokens=20,
            ),
            StepRecord(
                step_index=1,
                thought="Done.",
                tool_call=ToolCall(name="finish", arguments={"summary": "Fixed."}),
                observation="Fixed.",
                latency_ms=500,
                prompt_tokens=150,
                completion_tokens=15,
            ),
        ],
        final_patch=final_patch,
        stop_reason=stop_reason,
        outcome=outcome,
        total_tokens=285,
        total_latency_ms=1000,
    )


def test_review_queue_persistence_and_badcase_report(tmp_path: Path) -> None:
    t_ok = _make_traj("run-ok", "fastapi-1", resolved=True)
    t_fail = _make_traj("run-fail", "fastapi-2", resolved=False, stop_reason=StopReason.MAX_STEPS)

    pending = create_pending_reviews([t_ok, t_fail], [], only_failed=True)
    assert [p.run_id for p in pending] == ["run-fail"]

    reviews_path = tmp_path / "reviews.jsonl"
    rec = ReviewRecord(
        run_id="run-fail",
        task_id="fastapi-2",
        split="train",
        status=ReviewStatus.REJECTED,
        failure_categories=[FailureCategory.LOGIC_ERROR],
        reviewer="lyydsheep",
        notes="Missed edge case.",
    )
    save_review_jsonl(rec, reviews_path)
    loaded = load_reviews_jsonl(reviews_path)
    assert loaded == [rec]

    card = summarize_trajectory_for_review(t_ok)
    assert "run-ok" in card and "read_file" in card

    md = render_badcases_md([t_ok, t_fail], loaded)
    assert "logic_error" in md
    assert "fastapi-2" in md


def test_export_sft_enforces_strict_gate_and_deduplicates(tmp_path: Path) -> None:
    tasks = {
        "fastapi-1": _make_task("fastapi-1", split="train"),
        "fastapi-2": _make_task("fastapi-2", split="train"),
        "loguru-1": _make_task("loguru-1", split="blind_test", repo="Delgan/loguru"),
    }
    t_valid = _make_traj("r1", "fastapi-1", resolved=True)
    t_dup = _make_traj("r2", "fastapi-1", resolved=True)
    t_unfinished = _make_traj("r3", "fastapi-2", resolved=True, stop_reason=StopReason.MAX_STEPS)
    t_failed = _make_traj("r4", "fastapi-2", resolved=False)
    t_unreviewed = _make_traj("r5", "fastapi-2", resolved=True)
    t_blind = _make_traj("r6", "loguru-1", split="blind_test", resolved=True)

    reviews = [
        ReviewRecord(
            run_id="r1",
            task_id="fastapi-1",
            split="train",
            status=ReviewStatus.APPROVED_FOR_SFT,
            reviewer="lyydsheep",
        ),
        ReviewRecord(
            run_id="r2",
            task_id="fastapi-1",
            split="train",
            status=ReviewStatus.APPROVED_FOR_SFT,
            reviewer="lyydsheep",
        ),
        ReviewRecord(
            run_id="r3",
            task_id="fastapi-2",
            split="train",
            status=ReviewStatus.APPROVED_FOR_SFT,
            reviewer="lyydsheep",
        ),
        ReviewRecord(
            run_id="r4",
            task_id="fastapi-2",
            split="train",
            status=ReviewStatus.REJECTED,
            failure_categories=[FailureCategory.LOGIC_ERROR],
            reviewer="lyydsheep",
        ),
        ReviewRecord(
            run_id="r6",
            task_id="loguru-1",
            split="blind_test",
            status=ReviewStatus.REGRESSION_ONLY,
            reviewer="lyydsheep",
        ),
    ]

    out_path = tmp_path / "sft.jsonl"
    stats = export_sft_dataset(
        [t_valid, t_dup, t_unfinished, t_failed, t_unreviewed, t_blind],
        reviews,
        tasks,
        out_path,
        require_finished=True,
    )
    assert stats.exported_count == 1
    assert stats.blind_test_exported == 0
    assert stats.skipped_duplicate == 1
    assert stats.skipped_unfinished == 1
    assert stats.skipped_unreviewed == 1
    assert stats.skipped_ineligible == 2
    assert stats.by_repo == {"fastapi/fastapi": 1}

    rows = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["run_id"] == "r1"
    assert rows[0]["loss_mask_policy"] == "assistant_only"
    assert [m["role"] for m in rows[0]["messages"]] == [
        "system",
        "user",
        "assistant",
        "tool",
        "assistant",
        "tool",
    ]

    card = render_data_card_md(stats, out_path)
    assert stats.output_sha256 in card
    assert "Blind test examples exported | 0" in card


def test_export_sft_compresses_long_observations_head_and_tail(tmp_path: Path) -> None:
    tasks = {"fastapi-1": _make_task("fastapi-1", split="train")}
    t_long = _make_traj("r-long", "fastapi-1", resolved=True)
    long_obs = "HEAD_MARKER\n" + ("x" * 2000) + "\nTAIL_MARKER"
    t_long = t_long.model_copy(
        update={
            "steps": [
                t_long.steps[0].model_copy(update={"observation": long_obs}),
                t_long.steps[1],
            ]
        }
    )
    review = ReviewRecord(
        run_id="r-long",
        task_id="fastapi-1",
        split="train",
        status=ReviewStatus.APPROVED_FOR_SFT,
        reviewer="lyydsheep",
    )
    out_path = tmp_path / "sft_compressed.jsonl"
    stats = export_sft_dataset(
        [t_long],
        [review],
        tasks,
        out_path,
        max_observation_chars=200,
    )
    assert stats.exported_count == 1
    row = json.loads(out_path.read_text(encoding="utf-8").splitlines()[0])
    tool_obs = row["messages"][3]["content"]
    assert len(tool_obs) <= 200
    assert tool_obs.startswith("HEAD_MARKER")
    assert tool_obs.endswith("TAIL_MARKER")
