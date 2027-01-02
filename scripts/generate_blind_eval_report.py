#!/usr/bin/env python3
"""Generate traceable blind_test evaluation report comparing v0 vs v1."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from postrl.agent import load_trajectories_jsonl
from postrl.evaluation import archive_eval_artifacts, render_blind_eval_report_md
from postrl.schemas import load_manifest_yaml


def main() -> int:
    parser = argparse.ArgumentParser(description="Render v0 vs v1 blind evaluation report.")
    parser.add_argument("--manifest", default="benchmarks/manifest.yaml")
    parser.add_argument("--v0", required=True, help="Path to v0 trajectories.jsonl")
    parser.add_argument("--v1", required=True, help="Path to candidate trajectories.jsonl")
    parser.add_argument("--candidate-label", default="v1", help="Archive label (e.g. v1, v2)")
    parser.add_argument("--training-summary", default="training/training_summary_v1.json")
    parser.add_argument("--output", default="evaluation/blind_eval_report.md")
    parser.add_argument("--archive-dir", default="evaluation/artifacts")
    args = parser.parse_args()

    manifest = load_manifest_yaml(Path(args.manifest))
    v0_trajs = load_trajectories_jsonl(Path(args.v0))
    v1_trajs = load_trajectories_jsonl(Path(args.v1))

    archive_root = Path(args.archive_dir)
    v0_art = archive_eval_artifacts(v0_trajs, archive_root, "v0")
    v1_art = archive_eval_artifacts(v1_trajs, archive_root, args.candidate_label)

    summary_path = Path(args.training_summary)
    training_summary = (
        json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else None
    )

    report = render_blind_eval_report_md(
        manifest,
        v0_trajs,
        v1_trajs,
        v0_artifacts=v0_art,
        v1_artifacts=v1_art,
        training_summary=training_summary,
    )
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    print(f"Wrote {out_path} ({len(v0_trajs)} v0, {len(v1_trajs)} v1 trajectories)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
