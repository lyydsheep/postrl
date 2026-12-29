# SFT training data card

- Output file: `training/sft_train.jsonl`
- SHA256: `25fa1068175b62a6b9c1384a03f889a6ebd1489e223c38f29a13c6606ece3454`
- Admission gate: `is_eligible_for_sft` (train split, test-verified `resolved=True`, human `approved_for_sft`, zero regressions)
- Loss masking: assistant tokens only (`tool` and `user` observations masked)

## Volume and filtering

| Metric | Count |
| :--- | ---: |
| Input trajectories | 119 |
| Exported SFT examples | 39 |
| Blind test examples exported | 0 |
| Skipped (unreviewed) | 0 |
| Skipped (ineligible / failed / rejected) | 80 |
| Skipped (unfinished max_steps) | 0 |
| Skipped (duplicate patch) | 0 |
| Average steps per trace | 15.18 |
| Average tokens per trace | 150081.6 |

## Breakdown by repository

| Repository | Examples |
| :--- | ---: |
| `encode/starlette` | 17 |
| `fastapi/fastapi` | 1 |
| `modelcontextprotocol/python-sdk` | 12 |
| `pydantic/pydantic-settings` | 9 |

## Breakdown by trajectory source model

| Model version | Examples |
| :--- | ---: |
| `teacher-claude-opus-5.5` | 38 |
| `teacher-deepseek-flash-max` | 1 |
