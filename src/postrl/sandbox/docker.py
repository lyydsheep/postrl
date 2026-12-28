from __future__ import annotations

import subprocess
import time
from types import TracebackType
from typing import Self

from postrl.sandbox.base import ExecResult, SandboxConfig, truncate_output

_READ_FILE_SCRIPT = (
    "import pathlib, sys\n"
    "p = pathlib.Path(sys.argv[1])\n"
    "start = int(sys.argv[2])\n"
    "end = int(sys.argv[3])\n"
    "if not p.exists():\n"
    "    sys.exit(2)\n"
    "if p.is_dir():\n"
    "    sys.exit(3)\n"
    "lines = p.read_text(encoding='utf-8', errors='replace').splitlines()\n"
    "sys.stdout.write('\\n'.join(lines[start - 1 : end]))\n"
)

_WRITE_FILE_SCRIPT = (
    "import pathlib, sys\n"
    "p = pathlib.Path(sys.argv[1])\n"
    "p.parent.mkdir(parents=True, exist_ok=True)\n"
    "p.write_bytes(sys.stdin.buffer.read())\n"
)

_TIMEOUT_KILL_GRACE_SEC = 2
_HOST_TIMEOUT_BUFFER_SEC = 5


def _decode_output(data: bytes | str | None) -> str:
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data


class DockerSandbox:
    def __init__(self, docker_bin: str = "docker") -> None:
        self._docker_bin = docker_bin
        self._container_id: str | None = None
        self._config: SandboxConfig | None = None

    @property
    def container_id(self) -> str | None:
        return self._container_id

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _require_started(self) -> tuple[str, SandboxConfig]:
        if self._container_id is None or self._config is None:
            raise RuntimeError("DockerSandbox has not been started")
        return self._container_id, self._config

    def start(self, config: SandboxConfig) -> None:
        if self._container_id is not None:
            self.close()

        run_cmd = [
            self._docker_bin,
            "run",
            "-d",
            "--workdir",
            config.workdir,
            "--memory",
            config.memory_limit,
            "--cpus",
            str(config.cpu_limit),
            "--pids-limit",
            str(config.pids_limit),
        ]
        if config.network_disabled:
            run_cmd.append("--network=none")
        run_cmd.extend([config.image, "sleep", "infinity"])

        proc = subprocess.run(run_cmd, capture_output=True, check=False)
        if proc.returncode != 0:
            err = _decode_output(proc.stderr).strip()
            raise RuntimeError(f"Failed to start docker container: {err}")

        container_id = _decode_output(proc.stdout).strip()
        if not container_id:
            raise RuntimeError("docker run did not return a container ID")

        self._container_id = container_id
        self._config = config

        checkout_script = 'git reset --hard && git clean -fdx && git checkout --detach --force "$1"'
        if config.strip_future_git_history:
            checkout_script += (
                ' && git for-each-ref --format="%(refname)"'
                ' | while IFS= read -r ref; do [ -n "$ref" ] && git update-ref -d "$ref"; done'
                " && rm -rf .git/logs .git/FETCH_HEAD .git/ORIG_HEAD .git/packed-refs"
                " .git/rr-cache .git/objects/info/commit-graph .git/objects/info/commit-graphs"
                " && git gc --prune=now -q"
            )

        try:
            checkout_proc = subprocess.run(
                [
                    self._docker_bin,
                    "exec",
                    "-w",
                    config.workdir,
                    container_id,
                    "sh",
                    "-c",
                    checkout_script,
                    "_",
                    config.base_commit,
                ],
                capture_output=True,
                timeout=config.default_timeout_sec,
                check=False,
            )
        except Exception:
            self.close()
            raise

        if checkout_proc.returncode != 0:
            err = _decode_output(checkout_proc.stderr).strip()
            self.close()
            raise RuntimeError(
                f"Failed to checkout base commit {config.base_commit}: {err}"
            )

    def exec(self, cmd: str, timeout: int | None = None) -> ExecResult:
        container_id, config = self._require_started()
        effective_timeout = timeout if timeout is not None else config.default_timeout_sec
        if effective_timeout <= 0:
            raise ValueError("timeout must be positive")

        host_timeout = effective_timeout + _TIMEOUT_KILL_GRACE_SEC + _HOST_TIMEOUT_BUFFER_SEC
        docker_cmd = [
            self._docker_bin,
            "exec",
            "-w",
            config.workdir,
            container_id,
            "timeout",
            "-k",
            str(_TIMEOUT_KILL_GRACE_SEC),
            str(effective_timeout),
            "sh",
            "-c",
            cmd,
        ]

        start_ts = time.monotonic()
        try:
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                timeout=host_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            duration_ms = int((time.monotonic() - start_ts) * 1000)
            raw_stdout = _decode_output(exc.stdout)
            raw_stderr = _decode_output(exc.stderr)
            stdout, out_trunc = truncate_output(raw_stdout, config.max_output_chars)
            stderr, err_trunc = truncate_output(raw_stderr, config.max_output_chars)
            return ExecResult(
                exit_code=124,
                stdout=stdout,
                stderr=stderr,
                timed_out=True,
                truncated=out_trunc or err_trunc,
                duration_ms=duration_ms,
            )

        duration_ms = int((time.monotonic() - start_ts) * 1000)
        killed_after_grace = (
            proc.returncode == 137
            and duration_ms >= (effective_timeout + _TIMEOUT_KILL_GRACE_SEC) * 1000 - 200
        )
        timed_out = proc.returncode == 124 or killed_after_grace
        exit_code = 124 if timed_out else proc.returncode

        raw_stdout = _decode_output(proc.stdout)
        raw_stderr = _decode_output(proc.stderr)
        stdout, out_trunc = truncate_output(raw_stdout, config.max_output_chars)
        stderr, err_trunc = truncate_output(raw_stderr, config.max_output_chars)

        return ExecResult(
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            timed_out=timed_out,
            truncated=out_trunc or err_trunc,
            duration_ms=duration_ms,
        )

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        container_id, config = self._require_started()
        if start_line < 1:
            raise ValueError("start_line must be >= 1")
        if end_line < start_line:
            raise ValueError("end_line must be >= start_line")

        proc = subprocess.run(
            [
                self._docker_bin,
                "exec",
                "-w",
                config.workdir,
                container_id,
                "python3",
                "-c",
                _READ_FILE_SCRIPT,
                path,
                str(start_line),
                str(end_line),
            ],
            capture_output=True,
            timeout=config.default_timeout_sec,
            check=False,
        )
        if proc.returncode == 2:
            raise FileNotFoundError(path)
        if proc.returncode == 3:
            raise IsADirectoryError(path)
        if proc.returncode != 0:
            err = _decode_output(proc.stderr).strip()
            raise RuntimeError(f"Failed to read file {path}: {err}")
        return _decode_output(proc.stdout)

    def write_file(self, path: str, content: str) -> None:
        container_id, config = self._require_started()
        proc = subprocess.run(
            [
                self._docker_bin,
                "exec",
                "-i",
                "-w",
                config.workdir,
                container_id,
                "python3",
                "-c",
                _WRITE_FILE_SCRIPT,
                path,
            ],
            input=content.encode("utf-8"),
            capture_output=True,
            timeout=config.default_timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            err = _decode_output(proc.stderr).strip()
            raise RuntimeError(f"Failed to write file {path}: {err}")

    def apply_patch(self, patch: str) -> ExecResult:
        container_id, config = self._require_started()
        start_ts = time.monotonic()
        try:
            proc = subprocess.run(
                [
                    self._docker_bin,
                    "exec",
                    "-i",
                    "-w",
                    config.workdir,
                    container_id,
                    "git",
                    "apply",
                    "--whitespace=nowarn",
                    "-",
                ],
                input=patch.encode("utf-8"),
                capture_output=True,
                timeout=config.default_timeout_sec,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            duration_ms = int((time.monotonic() - start_ts) * 1000)
            stdout, out_trunc = truncate_output(
                _decode_output(exc.stdout), config.max_output_chars
            )
            stderr, err_trunc = truncate_output(
                _decode_output(exc.stderr), config.max_output_chars
            )
            return ExecResult(
                exit_code=124,
                stdout=stdout,
                stderr=stderr,
                timed_out=True,
                truncated=out_trunc or err_trunc,
                duration_ms=duration_ms,
            )

        duration_ms = int((time.monotonic() - start_ts) * 1000)
        stdout, out_trunc = truncate_output(
            _decode_output(proc.stdout), config.max_output_chars
        )
        stderr, err_trunc = truncate_output(
            _decode_output(proc.stderr), config.max_output_chars
        )
        return ExecResult(
            exit_code=proc.returncode,
            stdout=stdout,
            stderr=stderr,
            timed_out=False,
            truncated=out_trunc or err_trunc,
            duration_ms=duration_ms,
        )

    def get_diff(self) -> str:
        container_id, config = self._require_started()
        proc = subprocess.run(
            [
                self._docker_bin,
                "exec",
                "-w",
                config.workdir,
                container_id,
                "git",
                "diff",
                "HEAD",
            ],
            capture_output=True,
            timeout=config.default_timeout_sec,
            check=False,
        )
        if proc.returncode != 0:
            err = _decode_output(proc.stderr).strip()
            raise RuntimeError(f"Failed to get git diff: {err}")
        return _decode_output(proc.stdout)

    def close(self) -> None:
        container_id = self._container_id
        self._container_id = None
        self._config = None
        if container_id is None:
            return
        subprocess.run(
            [self._docker_bin, "rm", "-f", container_id],
            capture_output=True,
            check=False,
        )
