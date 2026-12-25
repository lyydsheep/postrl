from __future__ import annotations

from pathlib import Path
from types import TracebackType
from typing import Self

import pytest

from postrl.benchmarks import TaskVerificationResult, verify_manifest, verify_task
from postrl.evaluation import evaluate_patch, parse_junit_xml, score_nodeids
from postrl.sandbox import ExecResult, SandboxConfig
from postrl.schemas import TaskManifest, TaskSpec

VALID_SHA = "91bd7fcf1fe2e678104014b5704188204ceb5245"
TEST_PATCH = "diff --git a/tests/server/test_sec.py b/tests/server/test_sec.py\n+new test\n"
GOLD_PATCH = "diff --git a/src/pkg/sec.py b/src/pkg/sec.py\n+fix\n"


def _make_task(task_id: str = "task-1") -> TaskSpec:
    return TaskSpec(
        task_id=task_id,
        repo="org/repo",
        repo_url="https://github.com/org/repo",
        license="MIT",
        base_commit=VALID_SHA,
        env_image="postrl-env/repo:v1",
        test_cmd="pytest -v tests/server/test_sec.py",
        issue_text="Fix duplicate headers",
        test_patch=TEST_PATCH,
        gold_patch=GOLD_PATCH,
        fail_to_pass=[
            "tests/server/test_sec.py::test_reject_duplicate_host",
        ],
        pass_to_pass=[
            "tests/server/test_sec.py::test_valid_host",
            "tests/server/test_sec.py::TestMiddleware::test_origin_check",
        ],
        split="train",
    )


class FakeSandbox:
    def __init__(
        self,
        *,
        apply_results: dict[str, ExecResult] | None = None,
        junit_xml: str | None = None,
        test_exit_code: int = 0,
        test_stdout: str = "pytest output",
        test_stderr: str = "",
        timed_out: bool = False,
    ) -> None:
        self.apply_results = apply_results or {}
        self.junit_xml = junit_xml
        self.test_exit_code = test_exit_code
        self.test_stdout = test_stdout
        self.test_stderr = test_stderr
        self.timed_out = timed_out
        self.config: SandboxConfig | None = None
        self.closed = False
        self.events: list[tuple[str, str]] = []
        self._files: dict[str, str] = {}

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def start(self, config: SandboxConfig) -> None:
        self.config = config
        self.events.append(("start", config.base_commit))

    def exec(self, cmd: str, timeout: int | None = None) -> ExecResult:
        self.events.append(("exec", cmd))
        if "--junitxml=/tmp/postrl_junit.xml" in cmd:
            if self.junit_xml is not None:
                self._files["/tmp/postrl_junit.xml"] = self.junit_xml
            return ExecResult(
                exit_code=124 if self.timed_out else self.test_exit_code,
                stdout=self.test_stdout,
                stderr=self.test_stderr,
                timed_out=self.timed_out,
            )
        return ExecResult(exit_code=0, stdout="", stderr="")

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        if path not in self._files:
            raise FileNotFoundError(path)
        lines = self._files[path].splitlines()
        return "\n".join(lines[start_line - 1 : end_line])

    def write_file(self, path: str, content: str) -> None:
        self._files[path] = content

    def apply_patch(self, patch: str) -> ExecResult:
        self.events.append(("apply_patch", patch))
        if patch in self.apply_results:
            return self.apply_results[patch]
        return ExecResult(exit_code=0, stdout="applied", stderr="")

    def get_diff(self) -> str:
        return ""

    def close(self) -> None:
        self.closed = True


def test_parse_junit_xml_handles_module_parametrized_and_class_tests() -> None:
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
      <testsuite name="pytest" tests="4" failures="1">
        <testcase classname="tests.server.test_transport_security" name="test_foo[asyncio]" />
        <testcase classname="tests.server.test_transport_security" name="test_foo[trio]">
          <failure message="boom">traceback</failure>
        </testcase>
        <testcase classname="tests.foo.test_bar.TestBaz" name="test_qux[1]" />
        <testcase classname="tests.foo.test_bar.TestBaz" name="test_skip">
          <skipped message="skip" />
        </testcase>
      </testsuite>
    </testsuites>
    """

    parsed = parse_junit_xml(xml)
    assert parsed == {
        "tests/server/test_transport_security.py::test_foo": [True, False],
        "tests/foo/test_bar.py::TestBaz::test_qux": [True],
        "tests/foo/test_bar.py::TestBaz::test_skip": [False],
    }
    assert parse_junit_xml("") == {}
    assert parse_junit_xml("<not-valid-xml") == {}


def test_score_nodeids_covers_module_parametrized_class_missing_and_skipped() -> None:
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
      <testsuite name="pytest">
        <testcase classname="tests.server.test_sec" name="test_pass">
          <system-out>ok</system-out>
        </testcase>
        <testcase classname="tests.server.test_sec" name="test_param_all_pass[asyncio]" />
        <testcase classname="tests.server.test_sec" name="test_param_all_pass[trio]" />
        <testcase classname="tests.server.test_sec" name="test_param_one_fails[asyncio]" />
        <testcase classname="tests.server.test_sec" name="test_param_one_fails[trio]">
          <failure message="failed">assert False</failure>
        </testcase>
        <testcase classname="tests.foo.test_bar.TestBaz" name="test_qux[v1]" />
        <testcase classname="tests.foo.test_bar.TestBaz" name="test_qux[v2]" />
        <testcase classname="tests.server.test_sec" name="test_skipped">
          <skipped message="not run" />
        </testcase>
        <testcase classname="tests.server.test_sec" name="test_errored">
          <error message="fixture error" />
        </testcase>
      </testsuite>
    </testsuites>
    """

    targets = [
        "tests/server/test_sec.py::test_pass",
        "tests/server/test_sec.py::test_param_all_pass",
        "tests/server/test_sec.py::test_param_one_fails",
        "tests/foo/test_bar.py::TestBaz::test_qux",
        "tests/server/test_sec.py::test_missing",
        "tests/server/test_sec.py::test_skipped",
        "tests/server/test_sec.py::test_errored",
    ]

    passed, total, status = score_nodeids(xml, targets)
    assert passed == 3
    assert total == 7
    assert status == {
        "tests/server/test_sec.py::test_pass": True,
        "tests/server/test_sec.py::test_param_all_pass": True,
        "tests/server/test_sec.py::test_param_one_fails": False,
        "tests/foo/test_bar.py::TestBaz::test_qux": True,
        "tests/server/test_sec.py::test_missing": False,
        "tests/server/test_sec.py::test_skipped": False,
        "tests/server/test_sec.py::test_errored": False,
    }


def test_evaluate_patch_unapplicable_model_patch(tmp_path: Path) -> None:
    task = _make_task()
    bad_patch = "diff --git a/src/missing.py b/src/missing.py\n@@ -1 +1 @@\n-old\n+new\n"
    sandbox = FakeSandbox(
        apply_results={
            bad_patch: ExecResult(exit_code=1, stdout="", stderr="error: patch does not apply")
        }
    )

    outcome = evaluate_patch(task, bad_patch, lambda: sandbox, artifacts_dir=tmp_path)

    assert outcome.resolved is False
    assert outcome.patch_applied is False
    assert outcome.f2p_passed == 0
    assert outcome.f2p_total == 1
    assert outcome.p2p_passed == 0
    assert outcome.p2p_total == 2
    assert outcome.regression_count == 0
    assert sandbox.closed is True
    assert [kind for kind, _ in sandbox.events] == ["start", "apply_patch"]

    assert outcome.patch_path == str(tmp_path / "patch.diff")
    assert outcome.test_log_path == str(tmp_path / "test.log")
    assert (tmp_path / "patch.diff").read_text(encoding="utf-8") == bad_patch
    assert "patch does not apply" in (tmp_path / "test.log").read_text(encoding="utf-8")


def test_evaluate_patch_resets_tests_before_test_patch_and_resolves(tmp_path: Path) -> None:
    task = _make_task()
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
      <testsuite name="pytest">
        <testcase classname="tests.server.test_sec" name="test_reject_duplicate_host[asyncio]" />
        <testcase classname="tests.server.test_sec" name="test_valid_host" />
        <testcase classname="tests.server.test_sec.TestMiddleware" name="test_origin_check" />
      </testsuite>
    </testsuites>
    """
    sandbox = FakeSandbox(junit_xml=xml, test_stdout="3 passed")

    outcome = evaluate_patch(
        task,
        GOLD_PATCH,
        lambda: sandbox,
        artifacts_dir=tmp_path,
        timeout_sec=90,
    )

    assert outcome.resolved is True
    assert outcome.patch_applied is True
    assert outcome.f2p_passed == 1
    assert outcome.f2p_total == 1
    assert outcome.p2p_passed == 2
    assert outcome.p2p_total == 2
    assert outcome.regression_count == 0
    assert sandbox.closed is True
    assert sandbox.config is not None
    assert sandbox.config.image == task.env_image
    assert sandbox.config.base_commit == task.base_commit
    assert sandbox.config.default_timeout_sec == 90

    assert sandbox.events == [
        ("start", task.base_commit),
        ("apply_patch", GOLD_PATCH),
        (
            "exec",
            "if [ -d tests ]; then git checkout HEAD -- tests/ && git clean -fd tests/; fi",
        ),
        ("apply_patch", TEST_PATCH),
        ("exec", f"{task.test_cmd} --junitxml=/tmp/postrl_junit.xml"),
    ]
    assert (tmp_path / "patch.diff").read_text(encoding="utf-8") == GOLD_PATCH
    assert "3 passed" in (tmp_path / "test.log").read_text(encoding="utf-8")


def test_evaluate_patch_partial_regression_sets_regression_count() -> None:
    task = _make_task()
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
      <testsuite name="pytest">
        <testcase classname="tests.server.test_sec" name="test_reject_duplicate_host" />
        <testcase classname="tests.server.test_sec" name="test_valid_host" />
        <testcase classname="tests.server.test_sec.TestMiddleware" name="test_origin_check">
          <failure message="regression" />
        </testcase>
      </testsuite>
    </testsuites>
    """
    sandbox = FakeSandbox(junit_xml=xml, test_exit_code=1)

    outcome = evaluate_patch(task, GOLD_PATCH, lambda: sandbox)

    assert outcome.resolved is False
    assert outcome.patch_applied is True
    assert outcome.f2p_passed == 1
    assert outcome.p2p_passed == 1
    assert outcome.p2p_total == 2
    assert outcome.regression_count == 1
    assert outcome.patch_path is None
    assert outcome.test_log_path is None


def test_evaluate_patch_missing_junit_xml_scores_zero() -> None:
    task = _make_task()
    sandbox = FakeSandbox(junit_xml=None, test_exit_code=2)

    outcome = evaluate_patch(task, GOLD_PATCH, lambda: sandbox)

    assert outcome.resolved is False
    assert outcome.patch_applied is True
    assert outcome.f2p_passed == 0
    assert outcome.p2p_passed == 0
    assert outcome.regression_count == 2


def test_evaluate_patch_broken_test_patch_raises_runtime_error() -> None:
    task = _make_task()
    sandbox = FakeSandbox(
        apply_results={
            TEST_PATCH: ExecResult(exit_code=1, stdout="", stderr="hunk failed")
        }
    )

    with pytest.raises(RuntimeError, match="test_patch"):
        evaluate_patch(task, GOLD_PATCH, lambda: sandbox)
    assert sandbox.closed is True


def _base_fail_f2p_pass_p2p_xml() -> str:
    return """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
      <testsuite name="pytest">
        <testcase classname="tests.server.test_sec" name="test_reject_duplicate_host">
          <failure message="bug present" />
        </testcase>
        <testcase classname="tests.server.test_sec" name="test_valid_host" />
        <testcase classname="tests.server.test_sec.TestMiddleware" name="test_origin_check" />
      </testsuite>
    </testsuites>
    """


def _all_pass_xml() -> str:
    return """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
      <testsuite name="pytest">
        <testcase classname="tests.server.test_sec" name="test_reject_duplicate_host" />
        <testcase classname="tests.server.test_sec" name="test_valid_host" />
        <testcase classname="tests.server.test_sec.TestMiddleware" name="test_origin_check" />
      </testsuite>
    </testsuites>
    """


def test_verify_task_passes_when_base_fails_f2p_and_gold_resolves(tmp_path: Path) -> None:
    task = _make_task("mcp-1")
    sandboxes = [
        FakeSandbox(junit_xml=_base_fail_f2p_pass_p2p_xml(), test_exit_code=1),
        FakeSandbox(junit_xml=_all_pass_xml(), test_exit_code=0),
    ]
    it = iter(sandboxes)

    result = verify_task(task, lambda: next(it), artifacts_dir=tmp_path)

    assert isinstance(result, TaskVerificationResult)
    assert result.task_id == "mcp-1"
    assert result.passed is True
    assert result.reason == ""
    assert result.base_outcome.f2p_passed == 0
    assert result.base_outcome.p2p_passed == 2
    assert result.base_outcome.resolved is False
    assert result.gold_outcome.resolved is True
    assert (tmp_path / "mcp-1" / "base" / "test.log").exists()
    assert (tmp_path / "mcp-1" / "gold" / "patch.diff").read_text(encoding="utf-8") == GOLD_PATCH


def test_verify_task_fails_when_f2p_already_passes_at_base() -> None:
    task = _make_task()
    sandboxes = [
        FakeSandbox(junit_xml=_all_pass_xml(), test_exit_code=0),
        FakeSandbox(junit_xml=_all_pass_xml(), test_exit_code=0),
    ]
    it = iter(sandboxes)

    result = verify_task(task, lambda: next(it))

    assert result.passed is False
    assert "fail_to_pass" in result.reason


def test_verify_task_fails_when_p2p_fails_at_base() -> None:
    task = _make_task()
    broken_base_xml = """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
      <testsuite name="pytest">
        <testcase classname="tests.server.test_sec" name="test_reject_duplicate_host">
          <failure message="bug" />
        </testcase>
        <testcase classname="tests.server.test_sec" name="test_valid_host">
          <failure message="broken env" />
        </testcase>
        <testcase classname="tests.server.test_sec.TestMiddleware" name="test_origin_check" />
      </testsuite>
    </testsuites>
    """
    sandboxes = [
        FakeSandbox(junit_xml=broken_base_xml, test_exit_code=1),
        FakeSandbox(junit_xml=_all_pass_xml(), test_exit_code=0),
    ]
    it = iter(sandboxes)

    result = verify_task(task, lambda: next(it))

    assert result.passed is False
    assert "pass_to_pass" in result.reason


def test_verify_task_fails_when_gold_does_not_resolve() -> None:
    task = _make_task()
    sandboxes = [
        FakeSandbox(junit_xml=_base_fail_f2p_pass_p2p_xml(), test_exit_code=1),
        FakeSandbox(junit_xml=_base_fail_f2p_pass_p2p_xml(), test_exit_code=1),
    ]
    it = iter(sandboxes)

    result = verify_task(task, lambda: next(it))

    assert result.passed is False
    assert "gold patch" in result.reason


def test_verify_manifest_runs_all_tasks() -> None:
    manifest = TaskManifest(tasks=[_make_task("t1"), _make_task("t2")])
    sandboxes = [
        FakeSandbox(junit_xml=_base_fail_f2p_pass_p2p_xml(), test_exit_code=1),
        FakeSandbox(junit_xml=_all_pass_xml(), test_exit_code=0),
        FakeSandbox(junit_xml=_all_pass_xml(), test_exit_code=0),
        FakeSandbox(junit_xml=_all_pass_xml(), test_exit_code=0),
    ]
    it = iter(sandboxes)

    results = verify_manifest(manifest, lambda: next(it))

    assert [r.task_id for r in results] == ["t1", "t2"]
    assert [r.passed for r in results] == [True, False]
