# Blind Test Evaluation Report (`v0` vs `v1`)

## Summary

- **Blind split size**: `41` tasks across `3` unseen repositories.
- **Harness version**: `v0=0.2.0`, `v1=0.2.0` (frozen identical).
- **Baseline (`qwen3.5-9b-v0`)**: `10/41` (`24.4%`; 34 completed, 7 context/timeout errors).
- **Post-trained (`qwen3.5-9b-v1`)**: `4/41` (`9.8%`; 40 completed, 1 context/timeout errors).
- **Net delta**: `-6` tasks (`-14.6` percentage points) — `2` newly fixed, `8` regressed.

## Overall Metrics

| Metric | `v0` Baseline | `v1` SFT | Delta |
| :--- | :---: | :---: | :---: |
| Resolved (full blind split) | 10/41 (24.4%) | 4/41 (9.8%) | -14.6 pp |
| Completed without API/context error | 34/41 | 40/41 | +6 |
| Patch applied | 34/34 | 40/40 | +6 |
| Tasks with P2P regressions | 1 | 1 | +0 |
| Avg steps / task | 23.8 | 24.2 | +0.4 |
| Avg tokens / task | 206792 | 169528 | -37264 |
| Stop reasons | `{'finished': 6, 'max_steps': 28}` | `{'finished': 3, 'max_steps': 37}` | — |

## Per-Repository Breakdown

| Repository | Tasks | `v0` Resolved | `v1` Resolved | Delta |
| :--- | :---: | :---: | :---: | :---: |
| `Delgan/loguru` | 5 | 1/5 (20.0%) | 1/5 (20.0%) | +0 (+0.0 pp) |
| `fastapi/typer` | 11 | 4/11 (36.4%) | 1/11 (9.1%) | -3 (-27.3 pp) |
| `pallets/click` | 25 | 5/25 (20.0%) | 2/25 (8.0%) | -3 (-12.0 pp) |

## Task-Level Diffs

- **Newly fixed in `v1` (2)**: `pallets-click-3896`, `loguru-1579`
- **Regressed in `v1` (8)**: `pallets-click-3858`, `pallets-click-3764`, `pallets-click-3534`, `pallets-click-3493`, `typer-2005`, `typer-1957`, `typer-1788`, `loguru-1590`
- **Resolved by both (2)**: `pallets-click-3739`, `typer-1820`

## Training Run Provenance (`v1`)

- **Base model**: `/root/autodl-tmp/models/Qwen3.5-9B`
- **Dataset SHA256**: `25fa1068175b62a6` (`39` examples)
- **LoRA config**: `r=32`, `alpha=64`, `lr=5e-05`, `epochs=3.0`
- **Final train loss**: `0.5001064459482829` in `1721.9s`

## Traceable Per-Task Results

| Task ID | Repo | `v0` | `v1` | `v0` Steps / Stop | `v1` Steps / Stop | `v0` Evidence | `v1` Evidence |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `pallets-click-3940` | `pallets/click` | FAIL (0/8 F2P, 15/15 P2P) | FAIL (0/8 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3940/candidate.patch) / [log](artifacts/v0/pallets-click-3940/test.log) | [patch](artifacts/v1/pallets-click-3940/candidate.patch) / [log](artifacts/v1/pallets-click-3940/test.log) |
| `pallets-click-3902` | `pallets/click` | FAIL (0/4 F2P, 15/15 P2P) | FAIL (0/4 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3902/candidate.patch) / [log](artifacts/v0/pallets-click-3902/test.log) | [patch](artifacts/v1/pallets-click-3902/candidate.patch) / [log](artifacts/v1/pallets-click-3902/test.log) |
| `pallets-click-3896` | `pallets/click` | MISSING | PASS (5/5 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v1/pallets-click-3896/candidate.patch) / [log](artifacts/v1/pallets-click-3896/test.log) |
| `pallets-click-3878` | `pallets/click` | FAIL (0/2 F2P, 15/15 P2P) | FAIL (0/2 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3878/candidate.patch) / [log](artifacts/v0/pallets-click-3878/test.log) | [patch](artifacts/v1/pallets-click-3878/candidate.patch) / [log](artifacts/v1/pallets-click-3878/test.log) |
| `pallets-click-3877` | `pallets/click` | FAIL (0/7 F2P, 15/15 P2P) | FAIL (0/7 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3877/candidate.patch) / [log](artifacts/v0/pallets-click-3877/test.log) | [patch](artifacts/v1/pallets-click-3877/candidate.patch) / [log](artifacts/v1/pallets-click-3877/test.log) |
| `pallets-click-3866` | `pallets/click` | FAIL (0/14 F2P, 15/15 P2P) | FAIL (0/14 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3866/candidate.patch) / [log](artifacts/v0/pallets-click-3866/test.log) | [patch](artifacts/v1/pallets-click-3866/candidate.patch) / [log](artifacts/v1/pallets-click-3866/test.log) |
| `pallets-click-3008` | `pallets/click` | MISSING | FAIL (0/2 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v1/pallets-click-3008/candidate.patch) / [log](artifacts/v1/pallets-click-3008/test.log) |
| `pallets-click-3910` | `pallets/click` | FAIL (0/3 F2P, 15/15 P2P) | FAIL (0/3 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3910/candidate.patch) / [log](artifacts/v0/pallets-click-3910/test.log) | [patch](artifacts/v1/pallets-click-3910/candidate.patch) / [log](artifacts/v1/pallets-click-3910/test.log) |
| `pallets-click-3901` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3901/candidate.patch) / [log](artifacts/v0/pallets-click-3901/test.log) | [patch](artifacts/v1/pallets-click-3901/candidate.patch) / [log](artifacts/v1/pallets-click-3901/test.log) |
| `pallets-click-3884` | `pallets/click` | FAIL (0/2 F2P, 15/15 P2P) | FAIL (0/2 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3884/candidate.patch) / [log](artifacts/v0/pallets-click-3884/test.log) | [patch](artifacts/v1/pallets-click-3884/candidate.patch) / [log](artifacts/v1/pallets-click-3884/test.log) |
| `pallets-click-3876` | `pallets/click` | FAIL (0/6 F2P, 15/15 P2P) | FAIL (0/6 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3876/candidate.patch) / [log](artifacts/v0/pallets-click-3876/test.log) | [patch](artifacts/v1/pallets-click-3876/candidate.patch) / [log](artifacts/v1/pallets-click-3876/test.log) |
| `pallets-click-3860` | `pallets/click` | FAIL (3/4 F2P, 14/15 P2P) | FAIL (0/4 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3860/candidate.patch) / [log](artifacts/v0/pallets-click-3860/test.log) | [patch](artifacts/v1/pallets-click-3860/candidate.patch) / [log](artifacts/v1/pallets-click-3860/test.log) |
| `pallets-click-3858` | `pallets/click` | PASS (1/1 F2P, 5/5 P2P) | FAIL (0/1 F2P, 5/5 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3858/candidate.patch) / [log](artifacts/v0/pallets-click-3858/test.log) | [patch](artifacts/v1/pallets-click-3858/candidate.patch) / [log](artifacts/v1/pallets-click-3858/test.log) |
| `pallets-click-3821` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3821/candidate.patch) / [log](artifacts/v0/pallets-click-3821/test.log) | [patch](artifacts/v1/pallets-click-3821/candidate.patch) / [log](artifacts/v1/pallets-click-3821/test.log) |
| `pallets-click-3818` | `pallets/click` | MISSING | FAIL (0/3 F2P, 1/1 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v1/pallets-click-3818/candidate.patch) / [log](artifacts/v1/pallets-click-3818/test.log) |
| `pallets-click-3805` | `pallets/click` | FAIL (0/2 F2P, 1/1 P2P) | FAIL (0/2 F2P, 1/1 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3805/candidate.patch) / [log](artifacts/v0/pallets-click-3805/test.log) | [patch](artifacts/v1/pallets-click-3805/candidate.patch) / [log](artifacts/v1/pallets-click-3805/test.log) |
| `pallets-click-3781` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3781/candidate.patch) / [log](artifacts/v0/pallets-click-3781/test.log) | [patch](artifacts/v1/pallets-click-3781/candidate.patch) / [log](artifacts/v1/pallets-click-3781/test.log) |
| `pallets-click-3777` | `pallets/click` | FAIL (2/4 F2P, 15/15 P2P) | FAIL (0/4 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3777/candidate.patch) / [log](artifacts/v0/pallets-click-3777/test.log) | [patch](artifacts/v1/pallets-click-3777/candidate.patch) / [log](artifacts/v1/pallets-click-3777/test.log) |
| `pallets-click-3767` | `pallets/click` | MISSING | FAIL (0/4 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v1/pallets-click-3767/candidate.patch) / [log](artifacts/v1/pallets-click-3767/test.log) |
| `pallets-click-3764` | `pallets/click` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3764/candidate.patch) / [log](artifacts/v0/pallets-click-3764/test.log) | [patch](artifacts/v1/pallets-click-3764/candidate.patch) / [log](artifacts/v1/pallets-click-3764/test.log) |
| `pallets-click-3769` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3769/candidate.patch) / [log](artifacts/v0/pallets-click-3769/test.log) | [patch](artifacts/v1/pallets-click-3769/candidate.patch) / [log](artifacts/v1/pallets-click-3769/test.log) |
| `pallets-click-3739` | `pallets/click` | PASS (2/2 F2P, 15/15 P2P) | PASS (2/2 F2P, 15/15 P2P) | 12 / `finished` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3739/candidate.patch) / [log](artifacts/v0/pallets-click-3739/test.log) | [patch](artifacts/v1/pallets-click-3739/candidate.patch) / [log](artifacts/v1/pallets-click-3739/test.log) |
| `pallets-click-3728` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 24 / `finished` | 16 / `finished` | [patch](artifacts/v0/pallets-click-3728/candidate.patch) / [log](artifacts/v0/pallets-click-3728/test.log) | [patch](artifacts/v1/pallets-click-3728/candidate.patch) / [log](artifacts/v1/pallets-click-3728/test.log) |
| `pallets-click-3534` | `pallets/click` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3534/candidate.patch) / [log](artifacts/v0/pallets-click-3534/test.log) | [patch](artifacts/v1/pallets-click-3534/candidate.patch) / [log](artifacts/v1/pallets-click-3534/test.log) |
| `pallets-click-3493` | `pallets/click` | PASS (1/1 F2P, 11/11 P2P) | FAIL (0/1 F2P, 11/11 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3493/candidate.patch) / [log](artifacts/v0/pallets-click-3493/test.log) | [patch](artifacts/v1/pallets-click-3493/candidate.patch) / [log](artifacts/v1/pallets-click-3493/test.log) |
| `typer-2070` | `fastapi/typer` | FAIL (0/2 F2P, 15/15 P2P) | FAIL (0/2 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-2070/candidate.patch) / [log](artifacts/v0/typer-2070/test.log) | [patch](artifacts/v1/typer-2070/candidate.patch) / [log](artifacts/v1/typer-2070/test.log) |
| `typer-2029` | `fastapi/typer` | FAIL (0/1 F2P, 12/12 P2P) | FAIL (0/1 F2P, 12/12 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-2029/candidate.patch) / [log](artifacts/v0/typer-2029/test.log) | [patch](artifacts/v1/typer-2029/candidate.patch) / [log](artifacts/v1/typer-2029/test.log) |
| `typer-2005` | `fastapi/typer` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-2005/candidate.patch) / [log](artifacts/v0/typer-2005/test.log) | [patch](artifacts/v1/typer-2005/candidate.patch) / [log](artifacts/v1/typer-2005/test.log) |
| `typer-1957` | `fastapi/typer` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1957/candidate.patch) / [log](artifacts/v0/typer-1957/test.log) | [patch](artifacts/v1/typer-1957/candidate.patch) / [log](artifacts/v1/typer-1957/test.log) |
| `typer-1972` | `fastapi/typer` | MISSING | FAIL (0/2 F2P, 2/2 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v1/typer-1972/candidate.patch) / [log](artifacts/v1/typer-1972/test.log) |
| `typer-1405` | `fastapi/typer` | FAIL (0/1 F2P, 7/7 P2P) | FAIL (0/1 F2P, 7/7 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1405/candidate.patch) / [log](artifacts/v0/typer-1405/test.log) | [patch](artifacts/v1/typer-1405/candidate.patch) / [log](artifacts/v1/typer-1405/test.log) |
| `typer-1410` | `fastapi/typer` | FAIL (0/2 F2P, 14/14 P2P) | FAIL (0/2 F2P, 14/14 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1410/candidate.patch) / [log](artifacts/v0/typer-1410/test.log) | [patch](artifacts/v1/typer-1410/candidate.patch) / [log](artifacts/v1/typer-1410/test.log) |
| `typer-1820` | `fastapi/typer` | PASS (1/1 F2P, 6/6 P2P) | PASS (1/1 F2P, 6/6 P2P) | 20 / `finished` | 7 / `finished` | [patch](artifacts/v0/typer-1820/candidate.patch) / [log](artifacts/v0/typer-1820/test.log) | [patch](artifacts/v1/typer-1820/candidate.patch) / [log](artifacts/v1/typer-1820/test.log) |
| `typer-1821` | `fastapi/typer` | FAIL (0/1 F2P, 8/8 P2P) | FAIL (0/1 F2P, 8/8 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1821/candidate.patch) / [log](artifacts/v0/typer-1821/test.log) | [patch](artifacts/v1/typer-1821/candidate.patch) / [log](artifacts/v1/typer-1821/test.log) |
| `typer-1791` | `fastapi/typer` | MISSING | FAIL (0/1 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v1/typer-1791/candidate.patch) / [log](artifacts/v1/typer-1791/test.log) |
| `typer-1788` | `fastapi/typer` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1788/candidate.patch) / [log](artifacts/v0/typer-1788/test.log) | [patch](artifacts/v1/typer-1788/candidate.patch) / [log](artifacts/v1/typer-1788/test.log) |
| `loguru-1595` | `Delgan/loguru` | FAIL (0/1 F2P, 10/10 P2P) | FAIL (0/1 F2P, 10/10 P2P) | 15 / `finished` | 20 / `finished` | [patch](artifacts/v0/loguru-1595/candidate.patch) / [log](artifacts/v0/loguru-1595/test.log) | [patch](artifacts/v1/loguru-1595/candidate.patch) / [log](artifacts/v1/loguru-1595/test.log) |
| `loguru-1596` | `Delgan/loguru` | FAIL (2/3 F2P, 11/11 P2P) | FAIL (0/3 F2P, 11/11 P2P) | 19 / `finished` | 25 / `max_steps` | [patch](artifacts/v0/loguru-1596/candidate.patch) / [log](artifacts/v0/loguru-1596/test.log) | [patch](artifacts/v1/loguru-1596/candidate.patch) / [log](artifacts/v1/loguru-1596/test.log) |
| `loguru-1590` | `Delgan/loguru` | PASS (2/2 F2P, 15/15 P2P) | FAIL (0/2 F2P, 14/15 P2P) | 20 / `finished` | 25 / `max_steps` | [patch](artifacts/v0/loguru-1590/candidate.patch) / [log](artifacts/v0/loguru-1590/test.log) | [patch](artifacts/v1/loguru-1590/candidate.patch) / [log](artifacts/v1/loguru-1590/test.log) |
| `loguru-1587` | `Delgan/loguru` | MISSING | MISSING | — | — | — | — |
| `loguru-1579` | `Delgan/loguru` | FAIL (0/1 F2P, 15/15 P2P) | PASS (1/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/loguru-1579/candidate.patch) / [log](artifacts/v0/loguru-1579/test.log) | [patch](artifacts/v1/loguru-1579/candidate.patch) / [log](artifacts/v1/loguru-1579/test.log) |

## Root Cause Analysis (`v1` Regression) & Release Decision

Despite a clean training loss curve (`0.8838 -> 0.4044`, average `0.5001` over 3 epochs), `v1` regressed on the unseen 3-repo blind split (`4/41 = 9.8%` vs `v0` `10/41 = 24.4%`, `-14.6 pp`, 8 regressions vs 2 newly fixed).

Trajectory-level behavioral forensics pinpoint the exact mechanism (**Silent-Teacher CoT Suppression**):

| Behavioral Metric | SFT Dataset (`39` traces) | `v0` Blind Eval | `v1` Blind Eval |
| :--- | :---: | :---: | :---: |
| Assistant turns with empty `thought` | `500/592` (**84.5%**) | `171/810` (21.1%) | `964/968` (**99.6%**) |
| Hallucinated / invalid tool names | 0 | 6 (`list`, `list_files`) | **0** |
| Context-overflow HTTP-400 errors (`24k`) | — | 6 | **1** |
| `search_code` calls | — | 288 | **578** (+101%) |
| `edit_file` calls | — | 45 | **23** (-49%) |
| Trajectories ending with empty patch | — | 11/34 (32.4%) | **31/40 (77.5%)** |

1. **What improved**: `v1` learned strict tool-schema compliance (`0` hallucinated tool names vs `6` in `v0`) and avoided runaway context bloat (`1` HTTP-400 vs `6` in `v0`, average tokens dropped from `206,792` to `169,528`), fixing two previously failing tasks (`pallets-click-3896`, `loguru-1579`) and cutting `typer-1820` from `20` to `7` steps (`finished`).
2. **Why accuracy dropped**: 38 of 39 SFT traces were sampled from a reasoning-heavy teacher whose internal chain-of-thought stayed outside assistant `content` (`84.5%` empty `thought`). Training a non-thinking student (`enable_thinking=False`) on silent tool calls suppressed `Qwen3.5-9B`'s natural-language planning (`21.1% -> 99.6%` empty thoughts), turning it into a blind search loop (`search_code` doubled, `edit_file` halved).
3. **Production gate decision**: **Block `v1` release and execute live rollback `v1 -> v0`** (recorded in [../deploy/rollback_drill_v1_to_v0.md](../deploy/rollback_drill_v1_to_v0.md)). Next `v2` iteration must retain explicit step-by-step planning thoughts (or train with native `<think>` mode enabled) and expand SFT volume to 100+ diverse traces.
