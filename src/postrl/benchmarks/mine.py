from __future__ import annotations

import json
import re
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from postrl.evaluation.evaluator import parse_junit_xml
from postrl.sandbox.base import SandboxBackend, SandboxConfig
from postrl.schemas.task import Split, TaskManifest, TaskSpec

_JUNIT_XML_PATH = "/tmp/postrl_mine_junit.xml"
_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
_FIX_KEYWORDS = (
    "fix",
    "bug",
    "error",
    "crash",
    "prevent",
    "handle",
    "avoid",
    "resolve",
    "correct",
    "reject",
    "preserve",
    "respect",
    "ensure",
    "raise",
    "support",
    "allow",
    "check",
    "validate",
    "strip",
    "escape",
)


class PullRequestMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    number: int = Field(ge=1)
    title: str
    body: str = ""
    merged_at: str | None = None
    merge_commit_sha: str | None = None


class MineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo: str
    split: Split
    env_image: str
    license: str = "MIT"
    target_count: int = Field(default=25, ge=1)
    max_prs_to_scan: int = Field(default=150, ge=1)
    max_source_files: int = Field(default=6, ge=1)
    max_patch_lines: int = Field(default=400, ge=1)
    max_p2p: int = Field(default=15, ge=1)
    timeout_sec: int = Field(default=120, ge=1)
    require_fix_keyword: bool = False
    min_issue_chars: int = Field(default=0, ge=0)


class SplitDiffResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gold_patch: str
    test_patch: str
    source_files: list[str]
    test_files: list[str]
    other_files: list[str]
    has_binary: bool


def is_test_path(path: str) -> bool:
    normalized = path.lstrip("./")
    parts = normalized.split("/")
    filename = parts[-1]
    if parts[0] in {"tests", "test"}:
        return True
    return filename.startswith("test_") or filename.endswith("_test.py")


def is_pytest_target_file(path: str) -> bool:
    if not path.endswith(".py") or not is_test_path(path):
        return False
    filename = path.rsplit("/", 1)[-1]
    return filename.startswith("test_") or filename.endswith("_test.py")


def split_unified_diff(diff_text: str) -> SplitDiffResult:
    sections: list[tuple[str, str]] = []
    current_path: str | None = None
    current_lines: list[str] = []

    for line in diff_text.splitlines(keepends=True):
        match = _DIFF_HEADER_RE.match(line.rstrip("\r\n"))
        if match:
            if current_path is not None:
                sections.append((current_path, "".join(current_lines)))
            current_path = match.group(2)
            current_lines = [line]
        elif current_path is not None:
            current_lines.append(line)

    if current_path is not None:
        sections.append((current_path, "".join(current_lines)))

    gold_chunks: list[str] = []
    test_chunks: list[str] = []
    source_files: list[str] = []
    test_files: list[str] = []
    other_files: list[str] = []
    has_binary = False

    for path, chunk in sections:
        if "GIT binary patch" in chunk or "Binary files " in chunk:
            has_binary = True
        if is_test_path(path):
            test_chunks.append(chunk)
            test_files.append(path)
        elif path.endswith(".py"):
            gold_chunks.append(chunk)
            source_files.append(path)
        else:
            other_files.append(path)

    return SplitDiffResult(
        gold_patch="".join(gold_chunks),
        test_patch="".join(test_chunks),
        source_files=sorted(set(source_files)),
        test_files=sorted(set(test_files)),
        other_files=sorted(set(other_files)),
        has_binary=has_binary,
    )


def count_changed_lines(patch_text: str) -> int:
    count = 0
    for line in patch_text.splitlines():
        if line.startswith(("+++", "---")):
            continue
        if line.startswith(("+", "-")):
            count += 1
    return count


def build_issue_text(title: str, body: str) -> str:
    clean_title = title.strip()
    clean_body = (body or "").strip()
    if not clean_body:
        return clean_title
    return f"{clean_title}\n\n{clean_body}"


def matches_fix_keyword(title: str) -> bool:
    lowered = title.lower()
    return any(word in lowered for word in _FIX_KEYWORDS)


def is_candidate_diff_eligible(
    split: SplitDiffResult,
    *,
    max_source_files: int = 6,
    max_patch_lines: int = 400,
) -> tuple[bool, str]:
    if split.has_binary:
        return False, "contains binary diff"
    if not split.source_files or not split.gold_patch.strip():
        return False, "no python source changes"
    if not split.test_files or not split.test_patch.strip():
        return False, "no test changes"
    pytest_targets = [f for f in split.test_files if is_pytest_target_file(f)]
    if not pytest_targets:
        return False, "no pytest test_*.py file modified"
    if len(split.source_files) > max_source_files:
        return False, f"too many source files ({len(split.source_files)} > {max_source_files})"
    changed = count_changed_lines(split.gold_patch)
    if changed < 1 or changed > max_patch_lines:
        return False, f"source changed lines out of range ({changed})"
    return True, ""


def discover_f2p_p2p(
    base_results: dict[str, list[bool]],
    gold_results: dict[str, list[bool]],
    *,
    max_p2p: int = 15,
) -> tuple[list[str], list[str]]:
    f2p: list[str] = []
    p2p: list[str] = []

    for nodeid in sorted(gold_results):
        gold_outcomes = gold_results[nodeid]
        if not gold_outcomes or not all(gold_outcomes):
            continue
        base_outcomes = base_results.get(nodeid)
        if not base_outcomes:
            continue
        if all(base_outcomes):
            p2p.append(nodeid)
        else:
            f2p.append(nodeid)

    return f2p, p2p[:max_p2p]


def make_task_id(repo: str, pr_number: int) -> str:
    slug = repo.replace("/", "-").lower()
    if slug == "modelcontextprotocol-python-sdk":
        slug = "mcp-python-sdk"
    elif slug.startswith("fastapi-"):
        slug = slug.removeprefix("fastapi-")
    elif slug.startswith("delgan-"):
        slug = slug.removeprefix("delgan-")
    return f"{slug}-{pr_number}"


def fetch_merged_prs_via_gh(repo: str, max_prs: int = 150) -> list[PullRequestMeta]:
    collected: list[PullRequestMeta] = []
    per_page = 100
    max_pages = max(1, (max_prs * 2 + per_page - 1) // per_page)

    for page in range(1, max_pages + 1):
        cmd = [
            "gh",
            "api",
            f"repos/{repo}/pulls?state=closed&sort=updated&direction=desc"
            f"&per_page={per_page}&page={page}",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"gh api failed for {repo}: {proc.stderr.strip()}")
        items: list[dict[str, Any]] = json.loads(proc.stdout)
        if not items:
            break
        for raw in items:
            if not raw.get("merged_at") or not raw.get("merge_commit_sha"):
                continue
            collected.append(
                PullRequestMeta(
                    number=int(raw["number"]),
                    title=str(raw.get("title") or ""),
                    body=str(raw.get("body") or ""),
                    merged_at=str(raw["merged_at"]),
                    merge_commit_sha=str(raw["merge_commit_sha"]),
                )
            )
            if len(collected) >= max_prs:
                return collected

    return collected


def _run_pytest_junit(
    sandbox: SandboxBackend,
    test_cmd: str,
    timeout_sec: int,
) -> dict[str, list[bool]]:
    sandbox.exec(f"rm -f {_JUNIT_XML_PATH}", timeout=timeout_sec)
    res = sandbox.exec(f"{test_cmd} --junitxml={_JUNIT_XML_PATH}", timeout=timeout_sec)
    if res.timed_out:
        return {}
    try:
        xml_text = sandbox.read_file(_JUNIT_XML_PATH, start_line=1, end_line=100000)
    except (FileNotFoundError, KeyError):
        return {}
    return parse_junit_xml(xml_text)


def _probe_pr_in_sandbox(
    pr: PullRequestMeta,
    config: MineConfig,
    sb: SandboxBackend,
) -> tuple[TaskSpec | None, str]:
    merge_sha = pr.merge_commit_sha
    if not merge_sha:
        return None, "missing merge_commit_sha"

    parent_res = sb.exec(f"git rev-parse --verify {shlex.quote(merge_sha)}^1")
    if parent_res.exit_code != 0:
        return None, "merge commit outside image git depth"
    base_commit = parent_res.stdout.strip().splitlines()[-1].strip()

    diff_res = sb.exec(
        f"git diff {shlex.quote(base_commit)} {shlex.quote(merge_sha)}",
        timeout=config.timeout_sec,
    )
    if diff_res.exit_code != 0 or diff_res.truncated:
        return None, "failed or truncated git diff"

    split = split_unified_diff(diff_res.stdout)
    ok, reason = is_candidate_diff_eligible(
        split,
        max_source_files=config.max_source_files,
        max_patch_lines=config.max_patch_lines,
    )
    if not ok:
        return None, reason

    pytest_targets = sorted(f for f in split.test_files if is_pytest_target_file(f))
    test_cmd = "pytest -v " + " ".join(shlex.quote(p) for p in pytest_targets)

    # Checkout base_commit cleanly and evaluate base (with test_patch only).
    co_res = sb.exec(f"git checkout -f {shlex.quote(base_commit)} && git clean -fdx")
    if co_res.exit_code != 0:
        return None, "failed to checkout base_commit"

    tp_res = sb.apply_patch(split.test_patch)
    if tp_res.exit_code != 0:
        return None, "test_patch did not apply cleanly at base"
    base_results = _run_pytest_junit(sb, test_cmd, config.timeout_sec)
    if not base_results:
        return None, "base pytest produced no junit results"

    # Reset and evaluate gold (gold_patch + test_patch).
    sb.exec(f"git checkout -f {shlex.quote(base_commit)} && git clean -fdx")
    gp_res = sb.apply_patch(split.gold_patch)
    if gp_res.exit_code != 0:
        return None, "gold_patch did not apply cleanly at base"
    tp_res2 = sb.apply_patch(split.test_patch)
    if tp_res2.exit_code != 0:
        return None, "test_patch failed after gold_patch"
    gold_results = _run_pytest_junit(sb, test_cmd, config.timeout_sec)
    if not gold_results:
        return None, "gold pytest produced no junit results"

    f2p, p2p = discover_f2p_p2p(base_results, gold_results, max_p2p=config.max_p2p)
    if not f2p:
        return None, "no fail_to_pass tests discovered"
    if not p2p:
        return None, "no pass_to_pass tests discovered"

    task = TaskSpec(
        task_id=make_task_id(config.repo, pr.number),
        repo=config.repo,
        repo_url=f"https://github.com/{config.repo}",
        license=config.license,
        source="real_pr",
        base_commit=base_commit,
        env_image=config.env_image,
        test_cmd=test_cmd,
        issue_text=build_issue_text(pr.title, pr.body),
        test_patch=split.test_patch,
        gold_patch=split.gold_patch,
        fail_to_pass=f2p,
        pass_to_pass=p2p,
        split=config.split,
        created_at=pr.merged_at,
    )
    return task, "accepted"


def get_image_head_commit(env_image: str) -> str:
    proc = subprocess.run(
        ["docker", "run", "--rm", "--network=none", env_image, "git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to read HEAD commit from {env_image}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def mine_repo_tasks(
    config: MineConfig,
    sandbox_factory: Callable[[], SandboxBackend],
    *,
    prs: list[PullRequestMeta] | None = None,
    anchor_commit: str | None = None,
    existing_task_ids: set[str] | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> list[TaskSpec]:
    candidates = (
        prs if prs is not None else fetch_merged_prs_via_gh(config.repo, config.max_prs_to_scan)
    )
    effective_anchor = anchor_commit or get_image_head_commit(config.env_image)
    seen_ids = set(existing_task_ids or set())
    accepted: list[TaskSpec] = []

    with sandbox_factory() as sb:
        sb.start(
            SandboxConfig(
                image=config.env_image,
                base_commit=effective_anchor,
                default_timeout_sec=config.timeout_sec,
                max_output_chars=2_000_000,
                strip_future_git_history=False,
            )
        )
        for pr in candidates:
            if len(accepted) >= config.target_count:
                break
            task_id = make_task_id(config.repo, pr.number)
            if task_id in seen_ids:
                continue
            if config.require_fix_keyword and not matches_fix_keyword(pr.title):
                if on_progress:
                    on_progress(f"[SKIP] {task_id}: title missing fix keyword")
                continue
            issue_text = build_issue_text(pr.title, pr.body)
            if config.min_issue_chars > 0 and len(issue_text) < config.min_issue_chars:
                if on_progress:
                    on_progress(
                        f"[SKIP] {task_id}: issue_text too short "
                        f"({len(issue_text)} < {config.min_issue_chars})"
                    )
                continue

            task, status = _probe_pr_in_sandbox(pr, config, sb)
            if task is not None:
                accepted.append(task)
                seen_ids.add(task.task_id)
                if on_progress:
                    on_progress(
                        f"[ACCEPT {len(accepted)}/{config.target_count}] {task.task_id} "
                        f"f2p={len(task.fail_to_pass)} p2p={len(task.pass_to_pass)}"
                    )
            elif on_progress:
                on_progress(f"[SKIP] {task_id}: {status}")

    return accepted


def save_manifest_yaml(manifest: TaskManifest, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = manifest.model_dump(mode="json", exclude_none=True)
    path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
