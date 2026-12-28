from __future__ import annotations

from types import TracebackType
from typing import Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from postrl.schemas.task import CommitSha, NonEmptyStr

_TRUNCATION_MARKER = "\n...[truncated]...\n"


class SandboxConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image: NonEmptyStr
    base_commit: CommitSha
    workdir: NonEmptyStr = "/testbed"
    network_disabled: bool = True
    memory_limit: NonEmptyStr = "1g"
    cpu_limit: float = Field(default=1.0, gt=0)
    pids_limit: int = Field(default=128, gt=0)
    default_timeout_sec: int = Field(default=60, gt=0)
    max_output_chars: int = Field(default=8000, gt=0)
    strip_future_git_history: bool = True


class ExecResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    truncated: bool = False
    duration_ms: int = Field(default=0, ge=0)


def truncate_output(text: str, max_chars: int) -> tuple[str, bool]:
    if max_chars < 0:
        raise ValueError("max_chars must be non-negative")
    if len(text) <= max_chars:
        return text, False
    if max_chars <= len(_TRUNCATION_MARKER):
        return text[:max_chars], True

    remaining = max_chars - len(_TRUNCATION_MARKER)
    head_len = (remaining + 1) // 2
    tail_len = remaining - head_len
    tail = text[-tail_len:] if tail_len > 0 else ""
    return f"{text[:head_len]}{_TRUNCATION_MARKER}{tail}", True


@runtime_checkable
class SandboxBackend(Protocol):
    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    def start(self, config: SandboxConfig) -> None: ...

    def exec(self, cmd: str, timeout: int | None = None) -> ExecResult: ...

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str: ...

    def write_file(self, path: str, content: str) -> None: ...

    def apply_patch(self, patch: str) -> ExecResult: ...

    def get_diff(self) -> str: ...

    def close(self) -> None: ...
