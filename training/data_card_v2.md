# SFT training data card

- Output file: `training/sft_train_v2.jsonl`
- SHA256: `73119a141d7b5ae678b2a776e2d64a4386752c132b03dd4c41984c4f4044ed35`
- Admission gate: `is_eligible_for_sft` (train split, test-verified `resolved=True`, human `approved_for_sft`, zero regressions)
- Loss masking: assistant tokens only (`tool` and `user` observations masked)

## Volume and filtering

| Metric | Count |
| :--- | ---: |
| Input trajectories | 119 |
| Exported SFT examples | 56 |
| Blind test examples exported | 0 |
| Skipped (unreviewed) | 0 |
| Skipped (ineligible / failed / rejected) | 63 |
| Skipped (unfinished max_steps) | 0 |
| Skipped (duplicate patch) | 0 |
| Average steps per trace | 13.00 |
| Average tokens per trace | 125133.7 |

## Breakdown by repository

| Repository | Examples |
| :--- | ---: |
| `encode/starlette` | 18 |
| `fastapi/fastapi` | 5 |
| `modelcontextprotocol/python-sdk` | 19 |
| `pydantic/pydantic-settings` | 14 |

## Breakdown by trajectory source model

| Model version | Examples |
| :--- | ---: |
| `claude-opus-5.5-high-cot` | 56 |
