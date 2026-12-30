<div align="center">

# postrl

**An end-to-end, reproducible post-training pipeline for code-repair agents.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-72%20passed-brightgreen.svg)](tests/)
[![Benchmark](https://img.shields.io/badge/benchmark-160%20tasks%20%7C%207%20repos-orange.svg)](benchmarks/manifest.yaml)
[![Base Model](https://img.shields.io/badge/model-Qwen3.5--9B-purple.svg)](training/train_qlora.py)
[![Harness](https://img.shields.io/badge/harness-v0.2.0%20frozen-lightgrey.svg)](src/postrl/agent/harness.py)

[Quick Start](#quick-start) · [Highlights](#highlights) · [Benchmark & Results](#benchmark--results) · [CLI Reference](#cli-reference) · [Tutorials](#tutorials) · [Roadmap](#roadmap)

</div>

<p align="center">
  <img src="docs/assets/pipeline.svg" alt="postrl closed-loop pipeline" width="100%" />
</p>

`postrl` implements the full post-training loop for software-engineering agents on real Python bug-fix tasks: automated PR mining, isolated offline Docker sandboxes, human-reviewed trajectory curation, single-GPU QLoRA fine-tuning, same-spec blind evaluation, and versioned deployment rollback.

---

## Highlights

- **Isolated, anti-cheating sandboxes.** Every agent run executes inside a network-disabled (`--network=none`), resource-capped container with future git history physically scrubbed (`src/postrl/sandbox/`).
- **Repo-disjoint benchmark with zero leakage.** 160 verified tasks across 7 open-source Python repos (119 `train` / 41 `blind_test`) audited for 0 repo, commit, file, and n-gram overlap ([leakage_report.md](benchmarks/leakage_report.md)).
- **Single-point SFT admission gate.** Only `train` trajectories that pass both `FAIL_TO_PASS` and `PASS_TO_PASS` tests in a fresh container and receive explicit human approval (`approved_for_sft`) can enter training.
- **Memory-efficient QLoRA for 248k-vocab models.** [train_qlora.py](training/train_qlora.py) computes `lm_head` projections only on supervised assistant tokens (`~10x` logits VRAM reduction), enabling 16k-context `Qwen/Qwen3.5-9B` (Gated DeltaNet + Full Attention) fine-tuning on one 40 GB A100.
- **Traceable evaluation & real rollback drill.** Every blind-test metric links directly to its per-task `.patch` and `test.log` ([blind_eval_report.md](evaluation/blind_eval_report.md)), paired with a verified `v1 -> v0` rollback drill ([rollback_drill_v1_to_v0.md](deploy/rollback_drill_v1_to_v0.md)).

---

## Quick Start

### 1. Install

Requires Python 3.11+, [`uv`](https://docs.astral.sh/uv/), and Docker (or Colima on macOS).

```bash
git clone https://github.com/lyydsheep/postrl.git
cd postrl
uv sync --extra dev
```

### 2. Verify tests and lint

```bash
uv run pytest -q
uv run ruff check .
```

### 3. Verify the 3-task MVP manifest

Build the offline sandbox image and run the two-phase admission check (base commit fails `FAIL_TO_PASS`; gold patch passes all tests):

```bash
docker build -t postrl-env/mcp-python-sdk:v1 -f docker/mcp-python-sdk.Dockerfile .
uv run postrl verify-manifest benchmarks/mvp_manifest.yaml
```

### 4. Run an agent on tasks

```bash
export OPENAI_API_KEY="your-key"
uv run postrl run benchmarks/mvp_manifest.yaml \
  --split train \
  --model your-model-name \
  --base-url https://api.openai.com/v1 \
  --max-steps 25 \
  --output-dir runs/demo
```

---

## Benchmark & Results

### Dataset splits

| Split | Tasks | Repositories | Overlap with other split |
| :--- | :---: | :--- | :---: |
| `train` | 119 | `modelcontextprotocol/python-sdk`, `fastapi/fastapi`, `encode/starlette`, `pydantic/pydantic-settings` | 0 |
| `blind_test` | 41 | `pallets/click`, `fastapi/typer`, `Delgan/loguru` | 0 |

### Same-spec blind evaluation (`Qwen/Qwen3.5-9B`)

Evaluated on all 41 unseen `blind_test` tasks under frozen `Harness 0.2.0` (`temperature=0.0`, `max_steps=25`, `max_model_len=24576`, `enable_thinking=False`):

| Metric | `v0` Baseline | `v1` QLoRA (39 traces) | Delta |
| :--- | :---: | :---: | :---: |
| **41-task blind resolve rate** | **10 / 41 (24.4%)** | 4 / 41 (9.8%) | `-14.6 pp` |
| Runs without context overflow | 34 / 41 (6 HTTP 400s) | **40 / 41** (1 HTTP 400) | `+6 runs` |
| Hallucinated tool names | 6 | **0** | `-6` |
| Empty-thought (`thought == ""`) rate | 21.1% | **99.6%** | `+78.5 pp` |

> **Why `v1` regressed — and why we kept the honest result:**
> Training loss dropped cleanly (`0.884 -> 0.404`), tool formatting became 100% clean (`0` hallucinated tools), and context stability improved (`40/41`). However, an audit of `v1`'s 39 teacher traces revealed that **84.5% of assistant steps had empty thoughts** (because the teacher model ran without `reasoning_effort`). Fine-tuning suppressed `Qwen3.5-9B`'s natural pre-tool planning (`21.1% -> 99.6%` empty thoughts), triggering blind `search_code` loops on unseen repos.
>
> `v1` triggered our blind-eval regression gate and was rolled back live to `v0` in 48 seconds ([rollback_drill_v1_to_v0.md](deploy/rollback_drill_v1_to_v0.md)). `v2` is now resampling the `train` split with explicit native CoT (`--reasoning-effort high` + teacher prompt suffix).

---

## CLI Reference

| Command | Purpose |
| :--- | :--- |
| `postrl verify-manifest <manifest>` | Run two-phase admission checks (`base` fails F2P, `gold` passes F2P + P2P). |
| `postrl mine --repo <owner/repo> ...` | Mine and sandbox-verify bug-fix tasks from merged GitHub PRs. |
| `postrl audit-leakage <manifest>` | Audit cross-split repo/commit/file/n-gram isolation and freeze `splits.json`. |
| `postrl run <manifest> --model <id>` | Execute `AgentHarness` in isolated containers and evaluate patches cleanly. |
| `postrl review-traces <traj.jsonl>` | Interactively review trajectories and record `ReviewRecord` decisions. |
| `postrl export-sft <manifest> ...` | Export human-approved, test-verified SFT JSONL and generate a data card. |

---

## Repository Layout

```text
postrl/
├── benchmarks/          # 160-task manifest, frozen splits, leakage audit report
├── deploy/              # Versioned service manifest, feedback queue, rollback drill
├── docker/              # 7 offline Python sandbox Dockerfiles
├── docs/                # Stage 0–3 tutorials + Excalidraw (.excalidraw / .svg) diagrams
├── evaluation/          # Traceable blind_eval_report.md + per-task patches & test.logs
├── scripts/             # Blind eval report generator and deployment drill verifier
├── src/postrl/
│   ├── agent/           # Frozen AgentHarness, tool dispatcher, OpenAI-compatible client
│   ├── benchmarks/      # PR miner, two-phase verifier, leakage auditor
│   ├── evaluation/      # Clean-container patch evaluator & report builder
│   ├── sandbox/         # SandboxBackend protocol + DockerSandbox implementation
│   ├── schemas/         # Strict Pydantic v2 contracts (TaskSpec, Trajectory, ReviewRecord)
│   └── training/        # Assistant-only loss masking, trace reviewer, SFT exporter
├── tests/               # 72 unit, contract, and end-to-end tests
└── training/            # QLoRA trainer, v1 data card, human reviews, training summary
```

---

## Tutorials

Each milestone includes a concise technical walkthrough and editable Excalidraw diagrams (`docs/assets/`):

| Stage | Guide | Key Artifacts |
| :---: | :--- | :--- |
| **0** | [Architecture & Data Contracts](docs/00_architecture.md) | `SandboxBackend`, `TaskSpec`, `Trajectory`, `ReviewRecord` |
| **1** | [MVP Closed-Loop Pipeline](docs/01_mvp_pipeline.md) | `DockerSandbox`, `AgentHarness`, clean evaluator |
| **2** | [Dataset Mining, Anti-Cheating & QLoRA SFT](docs/02_dataset_and_sft.md) | 160-task manifest, leakage audit, sparse-`lm_head` QLoRA |
| **3** | [Blind Evaluation, Deployment & Rollback](docs/03_eval_deploy_rollback.md) | 41-task traceable report, feedback queue, `v1 -> v0` drill |

---

## Roadmap

- [x] **Stage 0–1:** Typed schemas, offline Docker sandbox protocol, 3-task MVP pipeline
- [x] **Stage 2:** 7-repo 160-task benchmark, zero-leakage splits, `Qwen3.5-9B` QLoRA `v1`
- [x] **Stage 3:** 41-task traceable blind evaluation, root-cause diagnosis, live `v1 -> v0` rollback
- [ ] **`v2` Iteration:** Complete native CoT teacher resampling (`--reasoning-effort high`, 51/119 tasks collected so far), train gentler QLoRA `v2`, and verify positive blind-test gain over `v0`
