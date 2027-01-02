# Blind Test Evaluation Report (`v0` vs `v1`)

## Summary

- **Blind split size**: `41` tasks across `3` unseen repositories.
- **Harness version**: `v0=0.2.0`, `v1=0.2.0` (frozen identical).
- **Baseline (`qwen3.5-9b-v0`)**: `10/41` (`24.4%`; 34 completed, 7 context/timeout errors).
- **Post-trained (`qwen3.5-9b-v2`)**: `8/41` (`19.5%`; 39 completed, 2 context/timeout errors).
- **Net delta**: `-2` tasks (`-4.9` percentage points) — `3` newly fixed, `5` regressed.

## Overall Metrics

| Metric | `v0` Baseline | `v1` SFT | Delta |
| :--- | :---: | :---: | :---: |
| Resolved (full blind split) | 10/41 (24.4%) | 8/41 (19.5%) | -4.9 pp |
| Completed without API/context error | 34/41 | 39/41 | +5 |
| Patch applied | 34/34 | 39/39 | +5 |
| Tasks with P2P regressions | 1 | 1 | +0 |
| Avg steps / task | 23.8 | 23.5 | -0.3 |
| Avg tokens / task | 206792 | 181680 | -25112 |
| Stop reasons | `{'finished': 6, 'max_steps': 28}` | `{'finished': 5, 'max_steps': 34}` | — |

## Per-Repository Breakdown

| Repository | Tasks | `v0` Resolved | `v1` Resolved | Delta |
| :--- | :---: | :---: | :---: | :---: |
| `Delgan/loguru` | 5 | 1/5 (20.0%) | 0/5 (0.0%) | -1 (-20.0 pp) |
| `fastapi/typer` | 11 | 4/11 (36.4%) | 1/11 (9.1%) | -3 (-27.3 pp) |
| `pallets/click` | 25 | 5/25 (20.0%) | 7/25 (28.0%) | +2 (+8.0 pp) |

## Task-Level Diffs

- **Newly fixed in `v1` (3)**: `pallets-click-3901`, `pallets-click-3821`, `pallets-click-3781`
- **Regressed in `v1` (5)**: `pallets-click-3764`, `typer-2005`, `typer-1820`, `typer-1788`, `loguru-1590`
- **Resolved by both (5)**: `pallets-click-3858`, `pallets-click-3739`, `pallets-click-3534`, `pallets-click-3493`, `typer-1957`

## Training Run Provenance (`v1`)

- **Base model**: `/root/autodl-tmp/models/Qwen3.5-9B`
- **Dataset SHA256**: `73119a141d7b5ae6` (`56` examples)
- **LoRA config**: `r=16`, `alpha=32`, `lr=2e-05`, `epochs=2.0`
- **Final train loss**: `0.8291615886347634` in `1430.8s`

## Traceable Per-Task Results

| Task ID | Repo | `v0` | `v1` | `v0` Steps / Stop | `v1` Steps / Stop | `v0` Evidence | `v1` Evidence |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `pallets-click-3940` | `pallets/click` | FAIL (0/8 F2P, 15/15 P2P) | FAIL (0/8 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3940/candidate.patch) / [log](artifacts/v0/pallets-click-3940/test.log) | [patch](artifacts/v2/pallets-click-3940/candidate.patch) / [log](artifacts/v2/pallets-click-3940/test.log) |
| `pallets-click-3902` | `pallets/click` | FAIL (0/4 F2P, 15/15 P2P) | FAIL (0/4 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3902/candidate.patch) / [log](artifacts/v0/pallets-click-3902/test.log) | [patch](artifacts/v2/pallets-click-3902/candidate.patch) / [log](artifacts/v2/pallets-click-3902/test.log) |
| `pallets-click-3896` | `pallets/click` | MISSING | FAIL (0/5 F2P, 11/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v2/pallets-click-3896/candidate.patch) / [log](artifacts/v2/pallets-click-3896/test.log) |
| `pallets-click-3878` | `pallets/click` | FAIL (0/2 F2P, 15/15 P2P) | FAIL (0/2 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3878/candidate.patch) / [log](artifacts/v0/pallets-click-3878/test.log) | [patch](artifacts/v2/pallets-click-3878/candidate.patch) / [log](artifacts/v2/pallets-click-3878/test.log) |
| `pallets-click-3877` | `pallets/click` | FAIL (0/7 F2P, 15/15 P2P) | FAIL (1/7 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3877/candidate.patch) / [log](artifacts/v0/pallets-click-3877/test.log) | [patch](artifacts/v2/pallets-click-3877/candidate.patch) / [log](artifacts/v2/pallets-click-3877/test.log) |
| `pallets-click-3866` | `pallets/click` | FAIL (0/14 F2P, 15/15 P2P) | FAIL (0/14 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3866/candidate.patch) / [log](artifacts/v0/pallets-click-3866/test.log) | [patch](artifacts/v2/pallets-click-3866/candidate.patch) / [log](artifacts/v2/pallets-click-3866/test.log) |
| `pallets-click-3008` | `pallets/click` | MISSING | FAIL (0/2 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v2/pallets-click-3008/candidate.patch) / [log](artifacts/v2/pallets-click-3008/test.log) |
| `pallets-click-3910` | `pallets/click` | FAIL (0/3 F2P, 15/15 P2P) | FAIL (0/3 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3910/candidate.patch) / [log](artifacts/v0/pallets-click-3910/test.log) | [patch](artifacts/v2/pallets-click-3910/candidate.patch) / [log](artifacts/v2/pallets-click-3910/test.log) |
| `pallets-click-3901` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | PASS (1/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3901/candidate.patch) / [log](artifacts/v0/pallets-click-3901/test.log) | [patch](artifacts/v2/pallets-click-3901/candidate.patch) / [log](artifacts/v2/pallets-click-3901/test.log) |
| `pallets-click-3884` | `pallets/click` | FAIL (0/2 F2P, 15/15 P2P) | FAIL (1/2 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3884/candidate.patch) / [log](artifacts/v0/pallets-click-3884/test.log) | [patch](artifacts/v2/pallets-click-3884/candidate.patch) / [log](artifacts/v2/pallets-click-3884/test.log) |
| `pallets-click-3876` | `pallets/click` | FAIL (0/6 F2P, 15/15 P2P) | FAIL (0/6 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3876/candidate.patch) / [log](artifacts/v0/pallets-click-3876/test.log) | [patch](artifacts/v2/pallets-click-3876/candidate.patch) / [log](artifacts/v2/pallets-click-3876/test.log) |
| `pallets-click-3860` | `pallets/click` | FAIL (3/4 F2P, 14/15 P2P) | FAIL (0/4 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3860/candidate.patch) / [log](artifacts/v0/pallets-click-3860/test.log) | [patch](artifacts/v2/pallets-click-3860/candidate.patch) / [log](artifacts/v2/pallets-click-3860/test.log) |
| `pallets-click-3858` | `pallets/click` | PASS (1/1 F2P, 5/5 P2P) | PASS (1/1 F2P, 5/5 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3858/candidate.patch) / [log](artifacts/v0/pallets-click-3858/test.log) | [patch](artifacts/v2/pallets-click-3858/candidate.patch) / [log](artifacts/v2/pallets-click-3858/test.log) |
| `pallets-click-3821` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | PASS (1/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3821/candidate.patch) / [log](artifacts/v0/pallets-click-3821/test.log) | [patch](artifacts/v2/pallets-click-3821/candidate.patch) / [log](artifacts/v2/pallets-click-3821/test.log) |
| `pallets-click-3818` | `pallets/click` | MISSING | MISSING | — | — | — | — |
| `pallets-click-3805` | `pallets/click` | FAIL (0/2 F2P, 1/1 P2P) | FAIL (0/2 F2P, 1/1 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3805/candidate.patch) / [log](artifacts/v0/pallets-click-3805/test.log) | [patch](artifacts/v2/pallets-click-3805/candidate.patch) / [log](artifacts/v2/pallets-click-3805/test.log) |
| `pallets-click-3781` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | PASS (1/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3781/candidate.patch) / [log](artifacts/v0/pallets-click-3781/test.log) | [patch](artifacts/v2/pallets-click-3781/candidate.patch) / [log](artifacts/v2/pallets-click-3781/test.log) |
| `pallets-click-3777` | `pallets/click` | FAIL (2/4 F2P, 15/15 P2P) | FAIL (0/4 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3777/candidate.patch) / [log](artifacts/v0/pallets-click-3777/test.log) | [patch](artifacts/v2/pallets-click-3777/candidate.patch) / [log](artifacts/v2/pallets-click-3777/test.log) |
| `pallets-click-3767` | `pallets/click` | MISSING | FAIL (0/4 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v2/pallets-click-3767/candidate.patch) / [log](artifacts/v2/pallets-click-3767/test.log) |
| `pallets-click-3764` | `pallets/click` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3764/candidate.patch) / [log](artifacts/v0/pallets-click-3764/test.log) | [patch](artifacts/v2/pallets-click-3764/candidate.patch) / [log](artifacts/v2/pallets-click-3764/test.log) |
| `pallets-click-3769` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3769/candidate.patch) / [log](artifacts/v0/pallets-click-3769/test.log) | [patch](artifacts/v2/pallets-click-3769/candidate.patch) / [log](artifacts/v2/pallets-click-3769/test.log) |
| `pallets-click-3739` | `pallets/click` | PASS (2/2 F2P, 15/15 P2P) | PASS (2/2 F2P, 15/15 P2P) | 12 / `finished` | 6 / `finished` | [patch](artifacts/v0/pallets-click-3739/candidate.patch) / [log](artifacts/v0/pallets-click-3739/test.log) | [patch](artifacts/v2/pallets-click-3739/candidate.patch) / [log](artifacts/v2/pallets-click-3739/test.log) |
| `pallets-click-3728` | `pallets/click` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 24 / `finished` | 16 / `finished` | [patch](artifacts/v0/pallets-click-3728/candidate.patch) / [log](artifacts/v0/pallets-click-3728/test.log) | [patch](artifacts/v2/pallets-click-3728/candidate.patch) / [log](artifacts/v2/pallets-click-3728/test.log) |
| `pallets-click-3534` | `pallets/click` | PASS (1/1 F2P, 15/15 P2P) | PASS (1/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3534/candidate.patch) / [log](artifacts/v0/pallets-click-3534/test.log) | [patch](artifacts/v2/pallets-click-3534/candidate.patch) / [log](artifacts/v2/pallets-click-3534/test.log) |
| `pallets-click-3493` | `pallets/click` | PASS (1/1 F2P, 11/11 P2P) | PASS (1/1 F2P, 11/11 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/pallets-click-3493/candidate.patch) / [log](artifacts/v0/pallets-click-3493/test.log) | [patch](artifacts/v2/pallets-click-3493/candidate.patch) / [log](artifacts/v2/pallets-click-3493/test.log) |
| `typer-2070` | `fastapi/typer` | FAIL (0/2 F2P, 15/15 P2P) | FAIL (0/2 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-2070/candidate.patch) / [log](artifacts/v0/typer-2070/test.log) | [patch](artifacts/v2/typer-2070/candidate.patch) / [log](artifacts/v2/typer-2070/test.log) |
| `typer-2029` | `fastapi/typer` | FAIL (0/1 F2P, 12/12 P2P) | FAIL (0/1 F2P, 12/12 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-2029/candidate.patch) / [log](artifacts/v0/typer-2029/test.log) | [patch](artifacts/v2/typer-2029/candidate.patch) / [log](artifacts/v2/typer-2029/test.log) |
| `typer-2005` | `fastapi/typer` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-2005/candidate.patch) / [log](artifacts/v0/typer-2005/test.log) | [patch](artifacts/v2/typer-2005/candidate.patch) / [log](artifacts/v2/typer-2005/test.log) |
| `typer-1957` | `fastapi/typer` | PASS (1/1 F2P, 15/15 P2P) | PASS (1/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1957/candidate.patch) / [log](artifacts/v0/typer-1957/test.log) | [patch](artifacts/v2/typer-1957/candidate.patch) / [log](artifacts/v2/typer-1957/test.log) |
| `typer-1972` | `fastapi/typer` | MISSING | FAIL (0/2 F2P, 2/2 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v2/typer-1972/candidate.patch) / [log](artifacts/v2/typer-1972/test.log) |
| `typer-1405` | `fastapi/typer` | FAIL (0/1 F2P, 7/7 P2P) | FAIL (0/1 F2P, 7/7 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1405/candidate.patch) / [log](artifacts/v0/typer-1405/test.log) | [patch](artifacts/v2/typer-1405/candidate.patch) / [log](artifacts/v2/typer-1405/test.log) |
| `typer-1410` | `fastapi/typer` | FAIL (0/2 F2P, 14/14 P2P) | FAIL (0/2 F2P, 14/14 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1410/candidate.patch) / [log](artifacts/v0/typer-1410/test.log) | [patch](artifacts/v2/typer-1410/candidate.patch) / [log](artifacts/v2/typer-1410/test.log) |
| `typer-1820` | `fastapi/typer` | PASS (1/1 F2P, 6/6 P2P) | FAIL (0/1 F2P, 6/6 P2P) | 20 / `finished` | 13 / `finished` | [patch](artifacts/v0/typer-1820/candidate.patch) / [log](artifacts/v0/typer-1820/test.log) | [patch](artifacts/v2/typer-1820/candidate.patch) / [log](artifacts/v2/typer-1820/test.log) |
| `typer-1821` | `fastapi/typer` | FAIL (0/1 F2P, 8/8 P2P) | FAIL (0/1 F2P, 8/8 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1821/candidate.patch) / [log](artifacts/v0/typer-1821/test.log) | [patch](artifacts/v2/typer-1821/candidate.patch) / [log](artifacts/v2/typer-1821/test.log) |
| `typer-1791` | `fastapi/typer` | MISSING | FAIL (0/1 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v2/typer-1791/candidate.patch) / [log](artifacts/v2/typer-1791/test.log) |
| `typer-1788` | `fastapi/typer` | PASS (1/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 25 / `max_steps` | [patch](artifacts/v0/typer-1788/candidate.patch) / [log](artifacts/v0/typer-1788/test.log) | [patch](artifacts/v2/typer-1788/candidate.patch) / [log](artifacts/v2/typer-1788/test.log) |
| `loguru-1595` | `Delgan/loguru` | FAIL (0/1 F2P, 10/10 P2P) | FAIL (0/1 F2P, 10/10 P2P) | 15 / `finished` | 25 / `max_steps` | [patch](artifacts/v0/loguru-1595/candidate.patch) / [log](artifacts/v0/loguru-1595/test.log) | [patch](artifacts/v2/loguru-1595/candidate.patch) / [log](artifacts/v2/loguru-1595/test.log) |
| `loguru-1596` | `Delgan/loguru` | FAIL (2/3 F2P, 11/11 P2P) | FAIL (2/3 F2P, 11/11 P2P) | 19 / `finished` | 11 / `finished` | [patch](artifacts/v0/loguru-1596/candidate.patch) / [log](artifacts/v0/loguru-1596/test.log) | [patch](artifacts/v2/loguru-1596/candidate.patch) / [log](artifacts/v2/loguru-1596/test.log) |
| `loguru-1590` | `Delgan/loguru` | PASS (2/2 F2P, 15/15 P2P) | MISSING | 20 / `finished` | — | [patch](artifacts/v0/loguru-1590/candidate.patch) / [log](artifacts/v0/loguru-1590/test.log) | — |
| `loguru-1587` | `Delgan/loguru` | MISSING | FAIL (0/1 F2P, 15/15 P2P) | — | 25 / `max_steps` | — | [patch](artifacts/v2/loguru-1587/candidate.patch) / [log](artifacts/v2/loguru-1587/test.log) |
| `loguru-1579` | `Delgan/loguru` | FAIL (0/1 F2P, 15/15 P2P) | FAIL (0/1 F2P, 15/15 P2P) | 25 / `max_steps` | 22 / `finished` | [patch](artifacts/v0/loguru-1579/candidate.patch) / [log](artifacts/v0/loguru-1579/test.log) | [patch](artifacts/v2/loguru-1579/candidate.patch) / [log](artifacts/v2/loguru-1579/test.log) |
