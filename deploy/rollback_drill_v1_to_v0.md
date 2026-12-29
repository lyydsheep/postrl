# Live Deployment Verification & `v1 -> v0` Rollback Drill Record

This record documents the live deployment probe, failure-feedback routing, and executed `v1 -> v0` rollback against the dual-model vLLM service (`qwen3.5-9b-v0` base + `qwen3.5-9b-v1` LoRA adapter) backed by isolated local Docker sandboxes (`--network=none`).

## 1. Rollback Trigger

Frozen blind-test evaluation ([../evaluation/blind_eval_report.md](../evaluation/blind_eval_report.md)) failed the promotion gate:

- `qwen3.5-9b-v0` baseline: **`10/41` (`24.4%`)** resolved.
- `qwen3.5-9b-v1` SFT candidate: **`4/41` (`9.8%`)** resolved (`-14.6 pp`, 8 regressions caused by silent-teacher CoT suppression).

## 2. Executed Timeline (UTC)

| Phase | Timestamp (UTC) | Active Model (`deploy/service_manifest.yaml`) | Live Health & Tool Probe | Unseen Task Verification (`typer-2005`) | Feedback Queue Action | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Pre-rollback (`v1`)** | `2026-12-29T09:00:02Z` | `qwen3.5-9b-v1` | `200 OK`, `585 ms`, `read_file("README.md")` | `resolved=False` (`0/1` F2P, `15/15` P2P, `25` steps) | Auto-routed to `deploy/feedback_queue.jsonl` (`status=pending`, blocked from SFT) | [drill_step1_v1_active.json](drill_step1_v1_active.json) |
| **2. Manifest switch** | `2026-12-29T09:00:45Z` | `qwen3.5-9b-v1 -> qwen3.5-9b-v0` | `routing.active_model` updated to `qwen3.5-9b-v0`; `v1` marked `rolled_back` | — | — | [service_manifest.yaml](service_manifest.yaml) |
| **3. Post-rollback (`v0`)** | `2026-12-29T09:00:50Z` | `qwen3.5-9b-v0` | `200 OK`, `4960 ms`, `read_file("README.md")` | `resolved=True` (`1/1` F2P, `15/15` P2P, `25` steps) | Not enqueued (`enqueued_feedback=false`) | [drill_step2_v0_rolled_back.json](drill_step2_v0_rolled_back.json) |

## 3. Non-Automatic Failure Feedback Queue Verification

The failed live `v1` run (`run_id=7baab9a9672f45f8b56eec79733dd2d5`) was written to [feedback_queue.jsonl](feedback_queue.jsonl) with `status="pending"` and `reviewer="deploy-feedback-router"`. Because `is_eligible_for_sft` enforces `split == "train"`, `resolved == True`, and `status == "approved_for_sft"`, this failed production run can **never** enter SFT training automatically.

## 4. Verification Result

- **Rollback latency**: `< 5 seconds` manifest switch; **`48 seconds`** from `v1` probe failure to verified `v0` live health check (`09:00:02Z -> 09:00:50Z`), with full end-to-end sandbox task recovery confirmed (`typer-2005`: `0/1 -> 1/1` F2P, `15/15` P2P, `0` regressions).
- **Post-drill state**: `deploy/service_manifest.yaml` active route remains safely pinned to `qwen3.5-9b-v0`, and the cloud AutoDL A100 instance (`a6d5119dfa-9e2bee1d`) was immediately shut down (`已关机`) after artifact backup.
