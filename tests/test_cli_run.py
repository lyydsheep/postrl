from __future__ import annotations

from postrl.cli import _filter_tasks, build_parser
from postrl.schemas import TaskSpec

SHA = "a" * 40


def _task(task_id: str, repo: str, split: str) -> TaskSpec:
    return TaskSpec(
        task_id=task_id,
        repo=repo,
        repo_url=f"https://github.com/{repo}",
        license="MIT",
        base_commit=SHA,
        env_image="postrl-env/demo:v1",
        test_cmd="pytest -q",
        issue_text="Fix bug",
        test_patch="diff --git a/tests/test_a.py b/tests/test_a.py\n",
        gold_patch="diff --git a/src/a.py b/src/a.py\n",
        fail_to_pass=["tests/test_a.py::test_x"],
        pass_to_pass=["tests/test_a.py::test_y"],
        split=split,  # type: ignore[arg-type]
    )


def test_filter_tasks_by_split_and_repo() -> None:
    tasks = [
        _task("t1", "fastapi/fastapi", "train"),
        _task("t2", "modelcontextprotocol/python-sdk", "train"),
        _task("t3", "pallets/click", "blind_test"),
    ]
    assert [t.task_id for t in _filter_tasks(tasks, "train")] == ["t1", "t2"]
    assert [t.task_id for t in _filter_tasks(tasks, "train", repo="fastapi/fastapi")] == ["t1"]
    assert [t.task_id for t in _filter_tasks(tasks, "blind_test")] == ["t3"]


def test_cli_run_parser_accepts_resume_limit_repo_workers() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "run",
            "benchmarks/manifest.yaml",
            "--split",
            "train",
            "--repo",
            "fastapi/fastapi",
            "--limit",
            "10",
            "--resume",
            "--workers",
            "4",
            "--model",
            "deepseek-flash",
            "--reasoning-effort",
            "max",
        ]
    )
    assert args.repo == "fastapi/fastapi"
    assert args.limit == 10
    assert args.resume is True
    assert args.workers == 4
    assert args.reasoning_effort == "max"
    assert args.system_prompt_suffix == ""

    args_with_suffix = parser.parse_args(
        [
            "run",
            "benchmarks/manifest.yaml",
            "--model",
            "opus",
            "--system-prompt-suffix",
            "Explain briefly before each tool call.",
        ]
    )
    assert args_with_suffix.system_prompt_suffix == "Explain briefly before each tool call."
