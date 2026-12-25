from __future__ import annotations

from types import TracebackType
from typing import Self

import pytest
from pydantic import ValidationError

from postrl.sandbox import ExecResult, SandboxBackend, SandboxConfig, truncate_output

VALID_SHA = "0123456789abcdef" * 2 + "01234567"


class FakeSandbox:
    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.config: SandboxConfig | None = None
        self._files: dict[str, str] = {}
        self._patches: list[str] = []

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
        self.started = True

    def exec(self, cmd: str, timeout: int | None = None) -> ExecResult:
        return ExecResult(exit_code=0, stdout=f"ran: {cmd}", stderr="", duration_ms=5)

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        lines = self._files[path].splitlines()
        return "\n".join(lines[start_line - 1 : end_line])

    def write_file(self, path: str, content: str) -> None:
        self._files[path] = content

    def apply_patch(self, patch: str) -> ExecResult:
        self._patches.append(patch)
        return ExecResult(exit_code=0, stdout="applied", stderr="")

    def get_diff(self) -> str:
        return "\n".join(self._patches)

    def close(self) -> None:
        self.closed = True


def test_fake_sandbox_satisfies_protocol_and_operations() -> None:
    sandbox = FakeSandbox()
    assert isinstance(sandbox, SandboxBackend)

    config = SandboxConfig(image="postrl/click:py311", base_commit=VALID_SHA)
    with sandbox as sb:
        sb.start(config)
        sb.write_file("a.py", "line1\nline2\nline3\n")
        assert sb.read_file("a.py", start_line=2, end_line=3) == "line2\nline3"

        exec_res = sb.exec("pytest -q")
        assert exec_res.exit_code == 0
        assert "pytest -q" in exec_res.stdout

        patch_res = sb.apply_patch("diff --git a/a.py b/a.py")
        assert patch_res.exit_code == 0
        assert sb.get_diff() == "diff --git a/a.py b/a.py"
        assert sb.closed is False

    assert sandbox.started is True
    assert sandbox.closed is True


def test_context_manager_closes_on_exception() -> None:
    sandbox = FakeSandbox()

    with pytest.raises(RuntimeError, match="boom"):
        with sandbox as sb:
            sb.start(SandboxConfig(image="postrl/click:py311", base_commit=VALID_SHA))
            raise RuntimeError("boom")

    assert sandbox.closed is True


def test_sandbox_config_defaults_and_validation() -> None:
    config = SandboxConfig(image="postrl/click:py311", base_commit=VALID_SHA)
    assert config.workdir == "/testbed"
    assert config.network_disabled is True
    assert config.memory_limit == "1g"
    assert config.cpu_limit == 1.0
    assert config.pids_limit == 128
    assert config.default_timeout_sec == 60
    assert config.max_output_chars == 8000

    with pytest.raises(ValidationError):
        SandboxConfig(image="", base_commit=VALID_SHA)

    with pytest.raises(ValidationError):
        SandboxConfig(image="postrl/click:py311", base_commit="not-a-sha")

    with pytest.raises(ValidationError):
        SandboxConfig(image="postrl/click:py311", base_commit=VALID_SHA, cpu_limit=0)

    with pytest.raises(ValidationError):
        SandboxConfig(image="postrl/click:py311", base_commit=VALID_SHA, pids_limit=0)

    with pytest.raises(ValidationError):
        SandboxConfig(image="postrl/click:py311", base_commit=VALID_SHA, default_timeout_sec=0)

    with pytest.raises(ValidationError):
        SandboxConfig(image="postrl/click:py311", base_commit=VALID_SHA, max_output_chars=0)

    with pytest.raises(ValidationError):
        SandboxConfig(
            image="postrl/click:py311",
            base_commit=VALID_SHA,
            extra_option=True,  # type: ignore[call-arg]
        )


def test_exec_result_validation() -> None:
    with pytest.raises(ValidationError):
        ExecResult(exit_code=0, stdout="", stderr="", duration_ms=-1)

    with pytest.raises(ValidationError):
        ExecResult(exit_code=0, stdout="", stderr="", extra="nope")  # type: ignore[call-arg]


def test_truncate_output_boundaries() -> None:
    text = "abcdefghij"
    assert truncate_output(text, 20) == (text, False)
    assert truncate_output(text, len(text)) == (text, False)

    long_text = "START_" + ("x" * 200) + "_END"
    truncated, was_truncated = truncate_output(long_text, 60)
    assert was_truncated is True
    assert len(truncated) <= 60
    assert truncated.startswith("START_")
    assert truncated.endswith("_END")

    for tiny_limit in (0, 1, 5, 19, 20):
        out, flag = truncate_output(long_text, tiny_limit)
        assert flag is True
        assert len(out) <= tiny_limit

    assert truncate_output("", 0) == ("", False)

    with pytest.raises(ValueError, match="non-negative"):
        truncate_output("abc", -1)
