from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from postrl.sandbox import DockerSandbox, SandboxBackend, SandboxConfig

_TEST_IMAGE_TAG = "postrl-docker-sandbox-test:py311"

_TEST_DOCKERFILE = """\
FROM python:3.11-slim

RUN apt-get update \\
    && apt-get install -y --no-install-recommends git \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /testbed
RUN git init \\
    && git config user.email "test@postrl.local" \\
    && git config user.name "PostRL Test" \\
    && printf 'def greet() -> str:\\n    return "v1"\\n' > hello.py \\
    && git add hello.py \\
    && git commit -m "commit 1" \\
    && printf 'def greet() -> str:\\n    return "v2"\\n' > hello.py \\
    && git add hello.py \\
    && git commit -m "commit 2"
"""


@dataclass(frozen=True)
class SandboxTestImage:
    tag: str
    commit_1: str
    commit_2: str


@pytest.fixture(scope="module")
def sandbox_image(tmp_path_factory: pytest.TempPathFactory) -> SandboxTestImage:
    build_dir: Path = tmp_path_factory.mktemp("docker-sandbox-image")
    (build_dir / "Dockerfile").write_text(_TEST_DOCKERFILE, encoding="utf-8")

    build_proc = subprocess.run(
        ["docker", "build", "-q", "-t", _TEST_IMAGE_TAG, str(build_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    if build_proc.returncode != 0:
        pytest.fail(f"Failed to build test Docker image: {build_proc.stderr}")

    rev_proc = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            _TEST_IMAGE_TAG,
            "git",
            "-C",
            "/testbed",
            "rev-parse",
            "HEAD~1",
            "HEAD",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    commits = [line.strip() for line in rev_proc.stdout.splitlines() if line.strip()]
    assert len(commits) == 2
    return SandboxTestImage(tag=_TEST_IMAGE_TAG, commit_1=commits[0], commit_2=commits[1])


def test_docker_sandbox_protocol_and_lifecycle_guards() -> None:
    sandbox = DockerSandbox()
    assert isinstance(sandbox, SandboxBackend)

    sandbox.close()
    sandbox.close()

    with pytest.raises(RuntimeError, match="not been started"):
        sandbox.exec("echo hi")


def test_start_checks_out_base_commit(sandbox_image: SandboxTestImage) -> None:
    config = SandboxConfig(image=sandbox_image.tag, base_commit=sandbox_image.commit_1)
    with DockerSandbox() as sb:
        sb.start(config)
        assert sb.read_file("hello.py") == 'def greet() -> str:\n    return "v1"'
        head = sb.exec("git rev-parse HEAD")
        assert head.exit_code == 0
        assert head.stdout.strip() == sandbox_image.commit_1


def test_start_strips_future_git_history_and_blocks_git_cheating(
    sandbox_image: SandboxTestImage,
) -> None:
    config = SandboxConfig(image=sandbox_image.tag, base_commit=sandbox_image.commit_1)
    with DockerSandbox() as sb:
        sb.start(config)
        refs = sb.exec("git for-each-ref")
        assert refs.exit_code == 0
        assert refs.stdout.strip() == ""

        cat_future = sb.exec(f"git cat-file -e {sandbox_image.commit_2}")
        assert cat_future.exit_code != 0

        show_future = sb.exec(f"git show {sandbox_image.commit_2}")
        assert show_future.exit_code != 0

        fsck = sb.exec("git fsck --unreachable --no-reflogs")
        assert fsck.exit_code == 0
        assert fsck.stdout.strip() == ""


def test_network_isolation_blocks_outbound_requests(sandbox_image: SandboxTestImage) -> None:
    config = SandboxConfig(
        image=sandbox_image.tag,
        base_commit=sandbox_image.commit_1,
        network_disabled=True,
    )
    with DockerSandbox() as sb:
        sb.start(config)
        res = sb.exec(
            "python3 -c \"import socket; socket.create_connection(('1.1.1.1', 80), timeout=2)\""
        )
        assert res.exit_code != 0
        assert res.timed_out is False


def test_file_ops_patch_and_diff(sandbox_image: SandboxTestImage) -> None:
    config = SandboxConfig(image=sandbox_image.tag, base_commit=sandbox_image.commit_1)
    with DockerSandbox() as sb:
        sb.start(config)

        sb.write_file("nested/notes.txt", "line1\nline2\nline3\nline4\n")
        assert sb.read_file("nested/notes.txt", start_line=2, end_line=3) == "line2\nline3"

        with pytest.raises(FileNotFoundError):
            sb.read_file("missing_file.py")

        with pytest.raises(ValueError, match="start_line"):
            sb.read_file("hello.py", start_line=0, end_line=1)

        with pytest.raises(ValueError, match="end_line"):
            sb.read_file("hello.py", start_line=3, end_line=2)

        patch = (
            "diff --git a/hello.py b/hello.py\n"
            "--- a/hello.py\n"
            "+++ b/hello.py\n"
            "@@ -1,2 +1,2 @@\n"
            " def greet() -> str:\n"
            '-    return "v1"\n'
            '+    return "v1-patched"\n'
        )
        patch_res = sb.apply_patch(patch)
        assert patch_res.exit_code == 0
        assert sb.read_file("hello.py") == 'def greet() -> str:\n    return "v1-patched"'

        diff = sb.get_diff()
        assert '-    return "v1"' in diff
        assert '+    return "v1-patched"' in diff

        bad_patch_res = sb.apply_patch("not a valid patch\n")
        assert bad_patch_res.exit_code != 0


def test_exec_timeout_enforcement(sandbox_image: SandboxTestImage) -> None:
    config = SandboxConfig(image=sandbox_image.tag, base_commit=sandbox_image.commit_1)
    with DockerSandbox() as sb:
        sb.start(config)
        res = sb.exec("sleep 10", timeout=1)
        assert res.timed_out is True
        assert res.exit_code == 124
        assert res.duration_ms < 8000

        check = sb.exec(
            "python3 -c \"import pathlib; "
            "procs = [p.read_text(errors='ignore') "
            "for p in pathlib.Path('/proc').glob('[0-9]*/cmdline')]; "
            "print(any('sleep\\x0010' in c for c in procs))\""
        )
        assert check.exit_code == 0
        assert check.stdout.strip() == "False"


def test_exec_output_truncation(sandbox_image: SandboxTestImage) -> None:
    config = SandboxConfig(
        image=sandbox_image.tag,
        base_commit=sandbox_image.commit_1,
        max_output_chars=120,
    )
    with DockerSandbox() as sb:
        sb.start(config)
        res = sb.exec("python3 -c \"print('START_' + 'x' * 500 + '_END', end='')\"")
        assert res.exit_code == 0
        assert res.truncated is True
        assert len(res.stdout) <= 120
        assert res.stdout.startswith("START_")
        assert res.stdout.endswith("_END")


def test_context_manager_removes_container(sandbox_image: SandboxTestImage) -> None:
    config = SandboxConfig(image=sandbox_image.tag, base_commit=sandbox_image.commit_1)
    with DockerSandbox() as sb:
        sb.start(config)
        cid = sb.container_id
        assert cid is not None
        inspect_running = subprocess.run(
            ["docker", "inspect", cid],
            capture_output=True,
            check=False,
        )
        assert inspect_running.returncode == 0

    assert sb.container_id is None
    inspect_removed = subprocess.run(
        ["docker", "inspect", cid],
        capture_output=True,
        check=False,
    )
    assert inspect_removed.returncode != 0


def test_context_manager_removes_container_on_exception(
    sandbox_image: SandboxTestImage,
) -> None:
    config = SandboxConfig(image=sandbox_image.tag, base_commit=sandbox_image.commit_1)
    cid: str | None = None
    with pytest.raises(RuntimeError, match="boom"):
        with DockerSandbox() as sb:
            sb.start(config)
            cid = sb.container_id
            raise RuntimeError("boom")

    assert cid is not None
    inspect_removed = subprocess.run(
        ["docker", "inspect", cid],
        capture_output=True,
        check=False,
    )
    assert inspect_removed.returncode != 0


def test_start_invalid_commit_cleans_up_container(sandbox_image: SandboxTestImage) -> None:
    bad_sha = "deadbeef" * 5
    config = SandboxConfig(image=sandbox_image.tag, base_commit=bad_sha)
    sb = DockerSandbox()
    with pytest.raises(RuntimeError, match="Failed to checkout base commit"):
        sb.start(config)
    assert sb.container_id is None
