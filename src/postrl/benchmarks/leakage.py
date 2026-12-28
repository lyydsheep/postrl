from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from postrl.schemas.task import TaskManifest, TaskSpec

_WORD_RE = re.compile(r"[a-z0-9_]+")
_DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$", re.MULTILINE)


class SimilarityPair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    train_task_id: str
    blind_task_id: str
    similarity: float = Field(ge=0.0, le=1.0)


class LeakageReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    train_count: int = Field(ge=0)
    blind_test_count: int = Field(ge=0)
    train_repos: list[str]
    blind_test_repos: list[str]
    repo_overlap: list[str]
    commit_overlap: list[str]
    file_overlap: list[str]
    issue_threshold: float = Field(ge=0.0, le=1.0)
    patch_threshold: float = Field(ge=0.0, le=1.0)
    flagged_issue_pairs: list[SimilarityPair]
    flagged_patch_pairs: list[SimilarityPair]
    top_issue_pairs: list[SimilarityPair]
    top_patch_pairs: list[SimilarityPair]
    passed: bool


def extract_diff_files(patch_text: str) -> set[str]:
    files: set[str] = set()
    for match in _DIFF_FILE_RE.finditer(patch_text):
        files.add(match.group(2))
    return files


def normalize_patch_changes(patch_text: str) -> str:
    kept: list[str] = []
    for line in patch_text.splitlines():
        if line.startswith(("+++", "---", "diff --git ", "index ", "@@")):
            continue
        if line.startswith(("+", "-")):
            body = " ".join(line[1:].strip().split()).lower()
            if body:
                kept.append(body)
    return "\n".join(kept)


def word_ngrams(text: str, n: int = 3) -> set[tuple[str, ...]]:
    tokens = _WORD_RE.findall(text.lower())
    if not tokens:
        return set()
    if len(tokens) < n:
        return {tuple(tokens)}
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def jaccard_similarity(a: set[tuple[str, ...]], b: set[tuple[str, ...]]) -> float:
    if not a and not b:
        return 0.0
    union = len(a | b)
    if union == 0:
        return 0.0
    return len(a & b) / union


def audit_manifest_leakage(
    manifest: TaskManifest,
    *,
    issue_threshold: float = 0.60,
    patch_threshold: float = 0.70,
    top_k: int = 5,
) -> LeakageReport:
    train_tasks: list[TaskSpec] = [t for t in manifest.tasks if t.split == "train"]
    blind_tasks: list[TaskSpec] = [t for t in manifest.tasks if t.split == "blind_test"]

    train_repos = sorted({t.repo for t in train_tasks})
    blind_repos = sorted({t.repo for t in blind_tasks})
    repo_overlap = sorted(set(train_repos) & set(blind_repos))

    train_commits = {f"{t.repo}@{t.base_commit}" for t in train_tasks}
    blind_commits = {f"{t.repo}@{t.base_commit}" for t in blind_tasks}
    commit_overlap = sorted(train_commits & blind_commits)

    train_files: set[str] = set()
    for t in train_tasks:
        for path in extract_diff_files(t.gold_patch):
            train_files.add(f"{t.repo}:{path}")

    blind_files: set[str] = set()
    for t in blind_tasks:
        for path in extract_diff_files(t.gold_patch):
            blind_files.add(f"{t.repo}:{path}")

    file_overlap = sorted(train_files & blind_files)

    train_issue_grams = {t.task_id: word_ngrams(t.issue_text, 3) for t in train_tasks}
    blind_issue_grams = {t.task_id: word_ngrams(t.issue_text, 3) for t in blind_tasks}

    train_patch_grams = {
        t.task_id: word_ngrams(normalize_patch_changes(t.gold_patch), 3) for t in train_tasks
    }
    blind_patch_grams = {
        t.task_id: word_ngrams(normalize_patch_changes(t.gold_patch), 3) for t in blind_tasks
    }

    issue_pairs: list[SimilarityPair] = []
    patch_pairs: list[SimilarityPair] = []
    for train_t in train_tasks:
        for blind_t in blind_tasks:
            issue_sim = jaccard_similarity(
                train_issue_grams[train_t.task_id],
                blind_issue_grams[blind_t.task_id],
            )
            issue_pairs.append(
                SimilarityPair(
                    train_task_id=train_t.task_id,
                    blind_task_id=blind_t.task_id,
                    similarity=round(issue_sim, 4),
                )
            )
            patch_sim = jaccard_similarity(
                train_patch_grams[train_t.task_id],
                blind_patch_grams[blind_t.task_id],
            )
            patch_pairs.append(
                SimilarityPair(
                    train_task_id=train_t.task_id,
                    blind_task_id=blind_t.task_id,
                    similarity=round(patch_sim, 4),
                )
            )

    issue_pairs.sort(key=lambda p: (-p.similarity, p.train_task_id, p.blind_task_id))
    patch_pairs.sort(key=lambda p: (-p.similarity, p.train_task_id, p.blind_task_id))

    flagged_issue = [p for p in issue_pairs if p.similarity >= issue_threshold]
    flagged_patch = [p for p in patch_pairs if p.similarity >= patch_threshold]

    passed = (
        not repo_overlap
        and not commit_overlap
        and not file_overlap
        and not flagged_issue
        and not flagged_patch
    )

    return LeakageReport(
        train_count=len(train_tasks),
        blind_test_count=len(blind_tasks),
        train_repos=train_repos,
        blind_test_repos=blind_repos,
        repo_overlap=repo_overlap,
        commit_overlap=commit_overlap,
        file_overlap=file_overlap,
        issue_threshold=issue_threshold,
        patch_threshold=patch_threshold,
        flagged_issue_pairs=flagged_issue,
        flagged_patch_pairs=flagged_patch,
        top_issue_pairs=issue_pairs[:top_k],
        top_patch_pairs=patch_pairs[:top_k],
        passed=passed,
    )


def render_leakage_report_md(report: LeakageReport) -> str:
    status = "PASS" if report.passed else "FAIL"
    lines: list[str] = [
        "# Split isolation and leakage audit",
        "",
        f"Overall status: **{status}**",
        "",
        "## Dataset summary",
        "",
        "| Split | Tasks | Repositories |",
        "| :--- | ---: | :--- |",
        f"| `train` | {report.train_count} | {', '.join(report.train_repos) or 'none'} |",
        f"| `blind_test` | {report.blind_test_count} | "
        f"{', '.join(report.blind_test_repos) or 'none'} |",
        "",
        "## Hard isolation checks",
        "",
        "| Check | Violations | Result |",
        "| :--- | ---: | :--- |",
        f"| Repository overlap | {len(report.repo_overlap)} | "
        f"{'PASS' if not report.repo_overlap else 'FAIL'} |",
        f"| Commit overlap | {len(report.commit_overlap)} | "
        f"{'PASS' if not report.commit_overlap else 'FAIL'} |",
        f"| Source file overlap | {len(report.file_overlap)} | "
        f"{'PASS' if not report.file_overlap else 'FAIL'} |",
        f"| Issue 3-gram Jaccard >= {report.issue_threshold:.2f} | "
        f"{len(report.flagged_issue_pairs)} | "
        f"{'PASS' if not report.flagged_issue_pairs else 'FAIL'} |",
        f"| Patch 3-gram Jaccard >= {report.patch_threshold:.2f} | "
        f"{len(report.flagged_patch_pairs)} | "
        f"{'PASS' if not report.flagged_patch_pairs else 'FAIL'} |",
        "",
        "## Highest cross-split similarities",
        "",
        "### Issue text (3-gram Jaccard)",
        "",
    ]
    if report.top_issue_pairs:
        lines.extend(
            [
                "| Train task | Blind test task | Similarity |",
                "| :--- | :--- | ---: |",
            ]
        )
        for pair in report.top_issue_pairs:
            lines.append(
                f"| `{pair.train_task_id}` | `{pair.blind_task_id}` | {pair.similarity:.4f} |"
            )
    else:
        lines.append("No cross-split pairs to compare.")

    lines.extend(["", "### Normalized gold patch (3-gram Jaccard)", ""])
    if report.top_patch_pairs:
        lines.extend(
            [
                "| Train task | Blind test task | Similarity |",
                "| :--- | :--- | ---: |",
            ]
        )
        for pair in report.top_patch_pairs:
            lines.append(
                f"| `{pair.train_task_id}` | `{pair.blind_task_id}` | {pair.similarity:.4f} |"
            )
    else:
        lines.append("No cross-split pairs to compare.")

    lines.append("")
    return "\n".join(lines)


def write_splits_json(manifest: TaskManifest, manifest_path: Path, output_path: Path) -> str:
    manifest_sha256 = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    train_tasks = [t for t in manifest.tasks if t.split == "train"]
    blind_tasks = [t for t in manifest.tasks if t.split == "blind_test"]
    payload = {
        "manifest_path": str(manifest_path),
        "manifest_sha256": manifest_sha256,
        "train": {
            "count": len(train_tasks),
            "repos": sorted({t.repo for t in train_tasks}),
            "task_ids": [t.task_id for t in train_tasks],
        },
        "blind_test": {
            "count": len(blind_tasks),
            "repos": sorted({t.repo for t in blind_tasks}),
            "task_ids": [t.task_id for t in blind_tasks],
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest_sha256
