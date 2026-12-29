# Baseline badcase analysis

- Total tasks: **119**
- Resolved: **53** (44.5%)
- Failed: **66**

## Failure category breakdown

| Category | Count |
| :--- | ---: |
| `loop_or_budget` | 50 |
| `logic_error` | 42 |
| `regression` | 13 |
| `localization_error` | 11 |

## Failed cases

| Task | Stop reason | Steps | Categories | Note |
| :--- | :--- | ---: | :--- | :--- |
| `encode-starlette-3435` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=4/6, p2p=15/15) -> excluded from SFT. |
| `encode-starlette-3491` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/6, p2p=15/15) -> excluded from SFT. |
| `encode-starlette-3544` | `finished` | 29 | logic_error | Unresolved (f2p=1/3, p2p=15/15) -> excluded from SFT. |
| `encode-starlette-3619` | `finished` | 7 | logic_error | Unresolved (f2p=0/1, p2p=15/15) -> excluded from SFT. |
| `encode-starlette-3671` | `max_steps` | 35 | localization_error, loop_or_budget | Unresolved (f2p=0/3, p2p=15/15) -> excluded from SFT. |
| `encode-starlette-3718` | `finished` | 7 | logic_error | Unresolved (f2p=0/1, p2p=6/6) -> excluded from SFT. |
| `encode-starlette-3724` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/2, p2p=15/15) -> excluded from SFT. |
| `fastapi-16553` | `max_steps` | 30 | localization_error, loop_or_budget | Unresolved (f2p=0/7, p2p=15/15) -> excluded from SFT. |
| `fastapi-16555` | `max_steps` | 30 | localization_error, loop_or_budget | Unresolved (f2p=0/26, p2p=10/10) -> excluded from SFT. |
| `fastapi-16557` | `max_steps` | 30 | localization_error, loop_or_budget | Unresolved (f2p=0/7, p2p=15/15) -> excluded from SFT. |
| `fastapi-16559` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=0/8, p2p=4/15) -> excluded from SFT. |
| `fastapi-16560` | `max_steps` | 30 | localization_error, loop_or_budget | Unresolved (f2p=0/7, p2p=15/15) -> excluded from SFT. |
| `fastapi-16564` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=0/5, p2p=14/15) -> excluded from SFT. |
| `fastapi-16573` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=5/10, p2p=2/3) -> excluded from SFT. |
| `fastapi-16579` | `finished` | 30 | logic_error | Unresolved (f2p=0/2, p2p=2/2) -> excluded from SFT. |
| `fastapi-16586` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=13/16, p2p=1/1) -> excluded from SFT. |
| `fastapi-16594` | `max_steps` | 30 | localization_error, loop_or_budget | Unresolved (f2p=0/32, p2p=15/15) -> excluded from SFT. |
| `fastapi-16596` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=17/27, p2p=15/15) -> excluded from SFT. |
| `fastapi-16598` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=0/3, p2p=0/11) -> excluded from SFT. |
| `fastapi-16605` | `finished` | 30 | logic_error | Unresolved (f2p=15/20, p2p=15/15) -> excluded from SFT. |
| `fastapi-16696` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=0/1, p2p=13/13) -> excluded from SFT. |
| `fastapi-16734` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=8/9, p2p=1/2) -> excluded from SFT. |
| `fastapi-16739` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=5/8, p2p=2/3) -> excluded from SFT. |
| `fastapi-16779` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=0/3, p2p=4/4) -> excluded from SFT. |
| `fastapi-16861` | `max_steps` | 30 | localization_error, loop_or_budget | Unresolved (f2p=0/25, p2p=15/15) -> excluded from SFT. |
| `fastapi-16904` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=1/4, p2p=2/2) -> excluded from SFT. |
| `fastapi-16974` | `max_steps` | 30 | localization_error, loop_or_budget | Unresolved (f2p=0/2, p2p=3/3) -> excluded from SFT. |
| `fastapi-17000` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=0/1, p2p=15/15) -> excluded from SFT. |
| `fastapi-17002` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=0/2, p2p=8/15) -> excluded from SFT. |
| `fastapi-17009` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=0/1, p2p=15/15) -> excluded from SFT. |
| `fastapi-17043` | `max_steps` | 30 | logic_error, loop_or_budget | Unresolved (f2p=0/4, p2p=8/8) -> excluded from SFT. |
| `mcp-python-sdk-4048` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=0/9, p2p=4/15) -> excluded from SFT. |
| `mcp-python-sdk-4068` | `max_steps` | 35 | localization_error, loop_or_budget | Unresolved (f2p=0/6, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4076` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=1/2, p2p=11/11) -> excluded from SFT. |
| `mcp-python-sdk-4080` | `finished` | 34 | regression | Unresolved (f2p=5/12, p2p=14/15) -> excluded from SFT. |
| `mcp-python-sdk-4082` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/1, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4084` | `max_steps` | 35 | regression, loop_or_budget | Unresolved (f2p=5/6, p2p=0/1) -> excluded from SFT. |
| `mcp-python-sdk-4090` | `max_steps` | 30 | regression, loop_or_budget | Unresolved (f2p=0/7, p2p=0/15) -> excluded from SFT. |
| `mcp-python-sdk-4091` | `max_steps` | 35 | localization_error, loop_or_budget | Unresolved (f2p=0/5, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4092` | `max_steps` | 35 | localization_error, loop_or_budget | Unresolved (f2p=0/3, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4094` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=4/7, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4097` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=5/9, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4099` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/4, p2p=2/2) -> excluded from SFT. |
| `mcp-python-sdk-4100` | `max_steps` | 35 | regression, loop_or_budget | Unresolved (f2p=1/1, p2p=14/15) -> excluded from SFT. |
| `mcp-python-sdk-4101` | `finished` | 35 | logic_error | Unresolved (f2p=1/4, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4102` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=2/8, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4103` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=3/4, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4104` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/4, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4142` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=1/6, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4152` | `finished` | 22 | logic_error | Unresolved (f2p=2/3, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4155` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=2/3, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4160` | `finished` | 16 | logic_error | Unresolved (f2p=1/2, p2p=15/15) -> excluded from SFT. |
| `mcp-python-sdk-4161` | `finished` | 11 | logic_error | Unresolved (f2p=3/6, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1083` | `finished` | 18 | regression | Unresolved (f2p=1/1, p2p=14/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1095` | `finished` | 14 | logic_error | Unresolved (f2p=1/4, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1101` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/3, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1122` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=1/4, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1124` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=1/2, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1126` | `finished` | 22 | logic_error | Unresolved (f2p=1/3, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1136` | `finished` | 33 | logic_error | Unresolved (f2p=1/4, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1142` | `finished` | 32 | logic_error | Unresolved (f2p=3/7, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1154` | `finished` | 6 | logic_error | Unresolved (f2p=1/2, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1163` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/1, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1174` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/2, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1177` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=0/4, p2p=15/15) -> excluded from SFT. |
| `pydantic-pydantic-settings-1185` | `max_steps` | 35 | logic_error, loop_or_budget | Unresolved (f2p=2/4, p2p=15/15) -> excluded from SFT. |
