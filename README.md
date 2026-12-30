# postrl

An engineering-first post-training pipeline for code-repair agents. It covers benchmark construction, isolated container sandboxes, verified trajectory curation, small-model QLoRA fine-tuning, same-spec blind evaluation, and versioned deployment rollback.

![Post-training closed-loop pipeline](docs/assets/pipeline.svg)

## Pipeline overview

1. **Benchmark and sandbox.** Select permissive, open-source Python bug-fix tasks with pinned commits and dependencies. Group environments by dependency version (checking out `base_commit` at runtime), split `train` and `blind_test` strictly by repository, and run near-duplicate leakage audits.
2. **Baseline (`v0`) and failure analysis.** Run the untuned small model under a fixed toolset and step budget, persist structured trajectories, and categorize failure modes.
3. **Trajectory curation and SFT (`v1`).** Admit only trajectories that pass sandbox tests (`FAIL_TO_PASS` and `PASS_TO_PASS`) and human review. Train a QLoRA adapter and record the data card, training config, and model version.
4. **Same-spec blind evaluation.** Evaluate `v0` and `v1` on the held-out `blind_test` split with identical harness settings. Link every metric back to its per-task `.patch` and test log.
5. **Deployment, feedback queue, and rollback.** Serve versioned adapters on new tasks, route failed traces to a human-review queue (never auto-training), and verify a live `v1 -> v0` rollback drill.

## Hard constraints

- **No host execution.** Run all model-generated code inside network-disabled, resource-limited containers.
- **Strict blind-test isolation.** Never use `blind_test` tasks for prompt tuning, trajectory sampling, or training.
- **No automatic retraining on failures.** Route failed traces to human review and test verification before admitting them as training candidates.

## Milestones

| Stage | Scope | Status | Doc |
| :--- | :--- | :--- | :--- |
| Stage 0 | Repository scaffold, sandbox protocol, and typed data schemas | Complete | [Architecture and data contracts](docs/00_architecture.md) |
| Stage 1 | 3-task MVP closed loop (Docker sandbox, Agent Harness, trace logging, and clean verification) | Complete | [Stage 1 MVP guide](docs/01_mvp_pipeline.md) |
| Stage 2 | 160 tasks across 7 repos (119 train / 41 blind test), anti-leakage and anti-cheating hardening, 119 human reviews (39 admitted), and `Qwen3.5-9B` QLoRA SFT | Complete | [Stage 2 dataset and SFT guide](docs/02_dataset_and_sft.md) |
| Stage 3 | 41-task same-spec blind comparison, root-cause attribution, versioned deployment, feedback queue, and live `v1 -> v0` rollback drill | Complete | [Stage 3 eval, deploy, and rollback](docs/03_eval_deploy_rollback.md) |

## Evaluation summary (`Qwen/Qwen3.5-9B`, 41-task 3-repo blind test)

| Metric | `v0` baseline | `v1` QLoRA (39 traces) | Key takeaway |
| :--- | :---: | :---: | :--- |
| 41-task blind resolve rate | **10/41 (24.4%)** | 4/41 (9.8%) | `v1` triggered the regression gate and rolled back live to `v0` |
| Runs without context overflow | 34/41 (6 HTTP 400s) | **40/41** (1 HTTP 400) | Improved multi-turn context stability |
| Hallucinated tool names | 6 | **0** | Tool-call format alignment held cleanly |
| Empty-thought (`thought == ""`) rate | 21.1% | **99.6%** | Root cause: 84.5% of steps in `v1` SFT data lacked explicit thoughts, suppressing planning |

## Key deliverables

1. **Tutorials and architecture diagrams:** [00_architecture.md](docs/00_architecture.md), [01_mvp_pipeline.md](docs/01_mvp_pipeline.md), [02_dataset_and_sft.md](docs/02_dataset_and_sft.md), [03_eval_deploy_rollback.md](docs/03_eval_deploy_rollback.md) (Excalidraw sources and SVG exports in `docs/assets/`).
2. **Task manifest and frozen splits:** [benchmarks/manifest.yaml](benchmarks/manifest.yaml) (160 tasks), [benchmarks/splits.json](benchmarks/splits.json).
3. **Isolated container sandboxes:** `docker/` (7 offline image Dockerfiles) and `src/postrl/sandbox/` (including physical scrubbing of future git history).
4. **Traceable blind evaluation artifacts:** [evaluation/blind_eval_report.md](evaluation/blind_eval_report.md) with per-task patches and test logs under `evaluation/artifacts/{v0,v1}/<task_id>/`.
5. **Data card, reviews, and leakage audit:** [training/data_card.md](training/data_card.md), [benchmarks/leakage_report.md](benchmarks/leakage_report.md), [training/reviews.jsonl](training/reviews.jsonl).
6. **Training script and run summary:** [training/train_qlora.py](training/train_qlora.py) (with sparse `lm_head` loss projection for the 248k vocabulary) and [training/training_summary_v1.json](training/training_summary_v1.json).
7. **Deployment manifest, feedback queue, and rollback drill:** [deploy/service_manifest.yaml](deploy/service_manifest.yaml), [deploy/feedback_queue.jsonl](deploy/feedback_queue.jsonl), [deploy/rollback_drill_v1_to_v0.md](deploy/rollback_drill_v1_to_v0.md).

## Local verification

Run these commands from the repository root to install dependencies, execute the test suite, and verify the 3-task MVP manifest:

```bash
uv sync --extra dev
uv run pytest -v
uv run ruff check .
uv run postrl verify-manifest benchmarks/mvp_manifest.yaml
```

## Documentation conventions

- Documentation follows the Google developer documentation style: short sentences, active voice, and clear structure.
- Diagrams use Excalidraw style; editable `.excalidraw` sources and exported `.svg` assets live in `docs/assets/`.
