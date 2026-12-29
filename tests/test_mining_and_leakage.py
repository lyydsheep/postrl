from __future__ import annotations

import json
from pathlib import Path
from types import TracebackType
from typing import Self

from postrl.benchmarks import (
    MineConfig,
    PullRequestMeta,
    audit_manifest_leakage,
    discover_f2p_p2p,
    mine_repo_tasks,
    render_leakage_report_md,
    save_manifest_yaml,
    split_unified_diff,
    write_splits_json,
)
from postrl.benchmarks.mine import is_candidate_diff_eligible, make_task_id
from postrl.sandbox.base import ExecResult, SandboxConfig
from postrl.schemas import TaskManifest, TaskSpec, load_manifest_yaml

SHA_BASE = "1" * 40
SHA_MERGE = "2" * 40
SHA_ANCHOR = "3" * 40
SHA_OTHER = "4" * 40

SAMPLE_DIFF = (
    "diff --git a/src/pkg/core.py b/src/pkg/core.py\n"
    "index 1111111..2222222 100644\n"
    "--- a/src/pkg/core.py\n"
    "+++ b/src/pkg/core.py\n"
    "@@ -1,3 +1,3 @@\n"
    " def add(a, b):\n"
    "-    return a - b\n"
    "+    return a + b\n"
    "diff --git a/tests/test_core.py b/tests/test_core.py\n"
    "index 3333333..4444444 100644\n"
    "--- a/tests/test_core.py\n"
    "+++ b/tests/test_core.py\n"
    "@@ -1,3 +1,6 @@\n"
    " def test_ok():\n"
    "     assert True\n"
    "+\n"
    "+def test_add():\n"
    "+    assert add(1, 2) == 3\n"
    "diff --git a/README.md b/README.md\n"
    "--- a/README.md\n"
    "+++ b/README.md\n"
    "@@ -1 +1 @@\n"
    "-old\n"
    "+new\n"
)


def _make_task(
    task_id: str,
    *,
    repo: str,
    split: str,
    base_commit: str = SHA_BASE,
    issue_text: str = "Fix bug in module",
    gold_patch: str = (
        "diff --git a/src/a.py b/src/a.py\n"
        "--- a/src/a.py\n"
        "+++ b/src/a.py\n"
        "@@ -1 +1 @@\n"
        "-x = 1\n"
        "+x = 2\n"
    ),
) -> TaskSpec:
    return TaskSpec(
        task_id=task_id,
        repo=repo,
        repo_url=f"https://github.com/{repo}",
        license="MIT",
        base_commit=base_commit,
        env_image="postrl-env/demo:v1",
        test_cmd="pytest -v tests/test_a.py",
        issue_text=issue_text,
        test_patch="diff --git a/tests/test_a.py b/tests/test_a.py\n",
        gold_patch=gold_patch,
        fail_to_pass=["tests/test_a.py::test_bug"],
        pass_to_pass=["tests/test_a.py::test_keep"],
        split=split,  # type: ignore[arg-type]
    )


def test_split_unified_diff_and_eligibility() -> None:
    split = split_unified_diff(SAMPLE_DIFF)
    assert split.source_files == ["src/pkg/core.py"]
    assert split.test_files == ["tests/test_core.py"]
    assert split.other_files == ["README.md"]
    assert split.has_binary is False
    assert "return a + b" in split.gold_patch
    assert "def test_add" in split.test_patch
    assert "README.md" not in split.gold_patch

    ok, reason = is_candidate_diff_eligible(split)
    assert ok is True
    assert reason == ""

    binary_diff = (
        SAMPLE_DIFF
        + "diff --git a/a.bin b/a.bin\nBinary files a/a.bin and b/a.bin differ\n"
    )
    ok_bin, reason_bin = is_candidate_diff_eligible(split_unified_diff(binary_diff))
    assert ok_bin is False
    assert "binary" in reason_bin


def test_discover_f2p_p2p_separates_fixed_and_stable_tests() -> None:
    base_results = {
        "tests/test_core.py::test_add": [False],
        "tests/test_core.py::test_ok": [True],
        "tests/test_core.py::test_param": [True, False],
        "tests/test_core.py::test_broken_always": [False],
    }
    gold_results = {
        "tests/test_core.py::test_add": [True],
        "tests/test_core.py::test_ok": [True],
        "tests/test_core.py::test_param": [True, True],
        "tests/test_core.py::test_broken_always": [False],
        "tests/test_core.py::test_only_in_gold": [True],
    }
    f2p, p2p = discover_f2p_p2p(base_results, gold_results, max_p2p=10)
    assert f2p == ["tests/test_core.py::test_add", "tests/test_core.py::test_param"]
    assert p2p == ["tests/test_core.py::test_ok"]


def test_make_task_id_shortens_known_owners() -> None:
    assert make_task_id("modelcontextprotocol/python-sdk", 42) == "mcp-python-sdk-42"
    assert make_task_id("fastapi/fastapi", 101) == "fastapi-101"
    assert make_task_id("Delgan/loguru", 7) == "loguru-7"
    assert make_task_id("fastapi/typer", 9) == "typer-9"


class _MiningFakeSandbox:
    def __init__(self, diff_text: str) -> None:
        self._diff_text = diff_text
        self._gold_applied = False

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None

    def start(self, config: SandboxConfig) -> None:
        return None

    def exec(self, cmd: str, timeout: int | None = None) -> ExecResult:
        if cmd.startswith("git rev-parse --verify"):
            return ExecResult(exit_code=0, stdout=SHA_BASE + "\n", stderr="")
        if cmd.startswith("git diff "):
            return ExecResult(exit_code=0, stdout=self._diff_text, stderr="")
        if cmd.startswith("git checkout -f "):
            self._gold_applied = False
            return ExecResult(exit_code=0, stdout="", stderr="")
        return ExecResult(exit_code=0, stdout="", stderr="")

    def apply_patch(self, patch_text: str) -> ExecResult:
        if "src/pkg/core.py" in patch_text:
            self._gold_applied = True
        return ExecResult(exit_code=0, stdout="", stderr="")

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        if self._gold_applied:
            return (
                '<testsuite name="pytest">'
                '<testcase classname="tests.test_core" name="test_ok"/>'
                '<testcase classname="tests.test_core" name="test_add"/>'
                "</testsuite>"
            )
        return (
            '<testsuite name="pytest">'
            '<testcase classname="tests.test_core" name="test_ok"/>'
            '<testcase classname="tests.test_core" name="test_add">'
            '<failure message="bad"/>'
            "</testcase>"
            "</testsuite>"
        )

    def write_file(self, path: str, content: str) -> None:
        return None

    def get_diff(self) -> str:
        return ""

    def close(self) -> None:
        return None


def test_mine_repo_tasks_end_to_end_and_yaml_roundtrip(tmp_path: Path) -> None:
    cfg = MineConfig(
        repo="Delgan/loguru",
        split="blind_test",
        env_image="postrl-env/loguru:v1",
        target_count=1,
    )
    prs = [
        PullRequestMeta(
            number=999,
            title="Fix add() subtraction bug",
            body="Returns a + b instead of a - b.",
            merged_at="2026-12-20T00:00:00Z",
            merge_commit_sha=SHA_MERGE,
        )
    ]
    tasks = mine_repo_tasks(
        cfg,
        lambda: _MiningFakeSandbox(SAMPLE_DIFF),
        prs=prs,
        anchor_commit=SHA_ANCHOR,
    )
    assert len(tasks) == 1
    task = tasks[0]
    assert task.task_id == "loguru-999"
    assert task.base_commit == SHA_BASE
    assert task.fail_to_pass == ["tests/test_core.py::test_add"]
    assert task.pass_to_pass == ["tests/test_core.py::test_ok"]

    out_yaml = tmp_path / "manifest.yaml"
    save_manifest_yaml(TaskManifest(version="1", tasks=tasks), out_yaml)
    reloaded = load_manifest_yaml(out_yaml)
    assert reloaded.tasks == tasks


def test_mine_repo_tasks_skips_short_issue_text() -> None:
    cfg = MineConfig(
        repo="encode/starlette",
        split="train",
        env_image="postrl-env/starlette:v1",
        target_count=2,
        min_issue_chars=120,
    )
    prs = [
        PullRequestMeta(
            number=101,
            title="Refactor routing",
            body="Short body",
            merged_at="2026-12-20T00:00:00Z",
            merge_commit_sha=SHA_MERGE,
        ),
        PullRequestMeta(
            number=102,
            title="Fix add() subtraction bug in core module",
            body="Detailed bug description: " + ("explains reproduction and root cause. " * 4),
            merged_at="2026-12-21T00:00:00Z",
            merge_commit_sha=SHA_MERGE,
        ),
    ]
    logs: list[str] = []
    tasks = mine_repo_tasks(
        cfg,
        lambda: _MiningFakeSandbox(SAMPLE_DIFF),
        prs=prs,
        anchor_commit=SHA_ANCHOR,
        on_progress=logs.append,
    )
    assert [t.task_id for t in tasks] == ["encode-starlette-102"]
    assert any("issue_text too short" in line for line in logs)


def test_leakage_audit_passes_for_disjoint_repos_and_writes_splits(tmp_path: Path) -> None:
    manifest = TaskManifest(
        version="1",
        tasks=[
            _make_task(
                "train-1",
                repo="fastapi/fastapi",
                split="train",
                base_commit=SHA_BASE,
                issue_text="Fix OpenAPI schema generation for nested generic models",
                gold_patch=(
                    "diff --git a/fastapi/openapi.py b/fastapi/openapi.py\n"
                    "--- a/fastapi/openapi.py\n"
                    "+++ b/fastapi/openapi.py\n"
                    "@@ -1 +1 @@\n"
                    "-return schema_old(model)\n"
                    "+return schema_generic(model, definitions)\n"
                ),
            ),
            _make_task(
                "blind-1",
                repo="Delgan/loguru",
                split="blind_test",
                base_commit=SHA_OTHER,
                issue_text="Prevent file rotation deadlock on Windows handler enqueue",
                gold_patch=(
                    "diff --git a/loguru/_file_sink.py b/loguru/_file_sink.py\n"
                    "--- a/loguru/_file_sink.py\n"
                    "+++ b/loguru/_file_sink.py\n"
                    "@@ -1 +1 @@\n"
                    "-self._rotate_now()\n"
                    "+with self._lock: self._rotate_safe()\n"
                ),
            ),
        ],
    )
    report = audit_manifest_leakage(manifest)
    assert report.passed is True
    assert report.repo_overlap == []
    assert report.commit_overlap == []
    assert report.file_overlap == []
    assert report.flagged_issue_pairs == []
    assert report.flagged_patch_pairs == []

    md = render_leakage_report_md(report)
    assert "Overall status: **PASS**" in md
    assert "`train-1`" in md and "`blind-1`" in md

    manifest_path = tmp_path / "manifest.yaml"
    save_manifest_yaml(manifest, manifest_path)
    splits_path = tmp_path / "splits.json"
    sha = write_splits_json(manifest, manifest_path, splits_path)
    splits_data = json.loads(splits_path.read_text(encoding="utf-8"))
    assert splits_data["manifest_sha256"] == sha
    assert splits_data["train"]["task_ids"] == ["train-1"]
    assert splits_data["blind_test"]["task_ids"] == ["blind-1"]


def test_leakage_audit_detects_repo_and_near_duplicate_violations() -> None:
    shared_issue = "Fix duplicate header validation bug in transport security middleware"
    manifest = TaskManifest(
        version="1",
        tasks=[
            _make_task(
                "train-1",
                repo="acme/shared",
                split="train",
                base_commit=SHA_BASE,
                issue_text=shared_issue,
            ),
            _make_task(
                "blind-1",
                repo="acme/shared",
                split="blind_test",
                base_commit=SHA_BASE,
                issue_text=shared_issue + " check",
            ),
        ],
    )
    report = audit_manifest_leakage(manifest, issue_threshold=0.60, patch_threshold=0.70)
    assert report.passed is False
    assert report.repo_overlap == ["acme/shared"]
    assert report.commit_overlap == [f"acme/shared@{SHA_BASE}"]
    assert report.file_overlap == ["acme/shared:src/a.py"]
    assert len(report.flagged_issue_pairs) == 1
    assert len(report.flagged_patch_pairs) == 1
