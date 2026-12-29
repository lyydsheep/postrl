# Split isolation and leakage audit

Overall status: **PASS**

## Dataset summary

| Split | Tasks | Repositories |
| :--- | ---: | :--- |
| `train` | 119 | encode/starlette, fastapi/fastapi, modelcontextprotocol/python-sdk, pydantic/pydantic-settings |
| `blind_test` | 41 | Delgan/loguru, fastapi/typer, pallets/click |

## Hard isolation checks

| Check | Violations | Result |
| :--- | ---: | :--- |
| Repository overlap | 0 | PASS |
| Commit overlap | 0 | PASS |
| Source file overlap | 0 | PASS |
| Issue 3-gram Jaccard >= 0.60 | 0 | PASS |
| Patch 3-gram Jaccard >= 0.70 | 0 | PASS |

## Highest cross-split similarities

### Issue text (3-gram Jaccard)

| Train task | Blind test task | Similarity |
| :--- | :--- | ---: |
| `fastapi-16560` | `typer-1972` | 0.4667 |
| `fastapi-16560` | `typer-2005` | 0.4667 |
| `fastapi-16557` | `typer-1972` | 0.4516 |
| `fastapi-16557` | `typer-2005` | 0.4516 |
| `fastapi-16579` | `typer-1972` | 0.4516 |

### Normalized gold patch (3-gram Jaccard)

| Train task | Blind test task | Similarity |
| :--- | :--- | ---: |
| `fastapi-16562` | `typer-2070` | 0.0496 |
| `pydantic-pydantic-settings-1073` | `pallets-click-3493` | 0.0294 |
| `fastapi-16598` | `typer-1821` | 0.0270 |
| `fastapi-16598` | `pallets-click-3493` | 0.0235 |
| `mcp-python-sdk-4099` | `pallets-click-3866` | 0.0215 |
