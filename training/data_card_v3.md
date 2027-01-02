# SFT training data card

- Output file: `training/sft_train_v3.jsonl`
- SHA256: `d08850a9151ccf67273a63db1d254e7b70e50352f8e827d791fd0fd88aaacd14`
- Admission gate: `is_eligible_for_sft` (train split, test-verified `resolved=True`, human `approved_for_sft`, zero regressions)
- Loss masking: assistant tokens only (`tool` and `user` observations masked)

## Volume and filtering

| Metric | Count |
| :--- | ---: |
| Input trajectories | 108 |
| Exported SFT examples | 12 |
| Blind test examples exported | 0 |
| Skipped (unreviewed) | 0 |
| Skipped (ineligible / failed / rejected) | 96 |
| Skipped (unfinished max_steps) | 0 |
| Skipped (duplicate patch) | 0 |
| Average steps per trace | 19.25 |
| Average tokens per trace | 150762.4 |

## Breakdown by repository

| Repository | Examples |
| :--- | ---: |
| `encode/starlette` | 6 |
| `modelcontextprotocol/python-sdk` | 6 |

## Breakdown by trajectory source model

| Model version | Examples |
| :--- | ---: |
| `qwen3.5-9b-v0-rft-p1` | 8 |
| `qwen3.5-9b-v0-rft-p2` | 4 |
