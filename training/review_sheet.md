# SFT 轨迹人工审核表（Stage 2）

本表汇总 `train` 集上已通过干净容器测试验收（`resolved=True`）且完整调用 `finish` 收尾的 **44 条候选轨迹**。
所有候选轨迹均已通过沙盒防未来提交泄漏校验（`0` 作弊尝试），且严格排除 `blind_test`。

## 1. 整体概览

- **候选总数**：44 条（去重后，每题 1 条最佳轨迹）
- **仓库分布**：`encode/starlette` (17)、`modelcontextprotocol/python-sdk` (16)、`pydantic/pydantic-settings` (9)、`fastapi/fastapi` (2)
- **教师来源**：`teacher-claude-opus-5.5` (42)、`teacher-deepseek-flash-max` (2)
- **长度适配**：原始长度 `<=16k` 占 **36/44**；若导出时对单步超长工具输出做 3,000 字符头尾压缩，`<=16k` 提升至 **39/44**（`<=20k` 占 **43/44**）。

## 2. 重点预警条目（需人工拍板）

| Task ID | 步数 | 原始 Tok | 压缩后 Tok | 改动行数 | 预警标签 | 修改文件 |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `encode-starlette-3599` | 11 | 7,355 | 4,907 | 4 | 空工具回合x1 | `starlette/formparsers.py` |
| `encode-starlette-3720` | 10 | 4,023 | 3,448 | 4 | 空工具回合x1 | `starlette/config.py` |
| `encode-starlette-3721` | 24 | 13,350 | 10,523 | 4 | 空工具回合x1 | `starlette/middleware/base.py`, `starlette/middleware/gzip.py`, `starlette/middleware/sessions.py` |
| `fastapi-14490` | 30 | 25,152 | 19,624 | 18 | 超长(>24k) / 空工具回合x1 | `fastapi/_compat/v2.py` |
| `mcp-python-sdk-4083` | 35 | 22,262 | 18,082 | 36 | 偏长(16k-24k) / 含文档改动 | `docs/servers/completions.md`, `src/mcp/server/mcpserver/server.py` |
| `mcp-python-sdk-4086` | 21 | 21,882 | 11,071 | 7 | 偏长(16k-24k) / 含文档改动 / 空工具回合x1 | `docs/servers/structured-output.md`, `src/mcp/server/mcpserver/utilities/func_metadata.py` |
| `mcp-python-sdk-4088` | 34 | 28,670 | 17,641 | 56 | 超长(>24k) / 含文档改动 | `docs/run/deploy.md`, `src/mcp/server/transport_security.py` |
| `mcp-python-sdk-4095` | 13 | 6,251 | 5,237 | 4 | 含文档改动 | `docs/troubleshooting.md`, `src/mcp/server/mcpserver/resources/resource_manager.py` |
| `mcp-python-sdk-4096` | 35 | 34,106 | 18,623 | 17 | 超长(>24k) | `src/mcp/server/auth/handlers/authorize.py`, `src/mcp/server/auth/provider.py` |
| `mcp-python-sdk-4105` | 25 | 14,190 | 9,890 | 17 | 空工具回合x1 | `src/mcp/server/mcpserver/resources/types.py` |
| `mcp-python-sdk-4123` | 35 | 26,518 | 20,586 | 40 | 超长(>24k) / 含文档改动 | `docs/client/index.md`, `docs/client/session-groups.md`, `docs/client/transports.md`, `docs_src/client/tutorial009.py` … |
| `mcp-python-sdk-4159` | 20 | 11,075 | 9,073 | 11 | 空工具回合x1 | `src/mcp/client/auth/oauth2.py` |
| `mcp-python-sdk-4173` | 27 | 18,265 | 10,998 | 2 | 偏长(16k-24k) / 空工具回合x1 | `src/mcp-types/mcp_types/_types.py` |
| `pydantic-pydantic-settings-1073` | 23 | 8,366 | 6,534 | 2 | 空工具回合x1 | `pydantic_settings/sources/providers/cli.py` |
| `pydantic-pydantic-settings-1074` | 33 | 24,714 | 15,779 | 1 | 超长(>24k) | `pydantic_settings/sources/providers/cli.py` |
| `pydantic-pydantic-settings-1152` | 19 | 9,120 | 7,739 | 3 | 空工具回合x1 | `pydantic_settings/sources/providers/cli.py` |
| `pydantic-pydantic-settings-1194` | 14 | 6,305 | 5,574 | 9 | 空工具回合x1 | `pydantic_settings/sources/providers/env.py` |

## 3. 全部 44 条候选轨迹清单

| # | Task ID | 仓库 | 教师 | 步数 | 原始 Tok | 压缩 Tok | Diff 行 | F2P | P2P | 修改文件 | 标记 |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| 1 | `encode-starlette-3186` | starlette | opus-5.5 | 6 | 2,122 | 2,002 | 3 | 1/1 | 11/11 | `starlette/middleware/sessions.py` | ✅ 干净 |
| 2 | `encode-starlette-3205` | starlette | opus-5.5 | 14 | 4,988 | 4,973 | 5 | 1/1 | 15/15 | `starlette/_exception_handler.py` | ✅ 干净 |
| 3 | `encode-starlette-3542` | starlette | opus-5.5 | 16 | 6,477 | 6,194 | 10 | 2/2 | 15/15 | `starlette/middleware/trustedhost.py`, `starlette/routing.py` | ✅ 干净 |
| 4 | `encode-starlette-3585` | starlette | opus-5.5 | 13 | 8,217 | 5,940 | 3 | 2/2 | 15/15 | `starlette/endpoints.py` | ✅ 干净 |
| 5 | `encode-starlette-3599` | starlette | opus-5.5 | 11 | 7,355 | 4,907 | 4 | 1/1 | 15/15 | `starlette/formparsers.py` | 空工具回合x1 |
| 6 | `encode-starlette-3617` | starlette | opus-5.5 | 6 | 2,888 | 2,172 | 8 | 1/1 | 15/15 | `starlette/datastructures.py` | ✅ 干净 |
| 7 | `encode-starlette-3631` | starlette | opus-5.5 | 22 | 10,160 | 8,451 | 13 | 1/1 | 15/15 | `starlette/middleware/gzip.py` | ✅ 干净 |
| 8 | `encode-starlette-3640` | starlette | opus-5.5 | 10 | 3,648 | 3,637 | 2 | 1/1 | 15/15 | `starlette/staticfiles.py` | ✅ 干净 |
| 9 | `encode-starlette-3651` | starlette | opus-5.5 | 6 | 2,349 | 2,342 | 2 | 1/1 | 12/12 | `starlette/middleware/sessions.py` | ✅ 干净 |
| 10 | `encode-starlette-3675` | starlette | opus-5.5 | 10 | 5,014 | 4,614 | 6 | 1/1 | 15/15 | `starlette/datastructures.py` | ✅ 干净 |
| 11 | `encode-starlette-3679` | starlette | opus-5.5 | 7 | 4,972 | 2,804 | 5 | 1/1 | 15/15 | `starlette/responses.py` | ✅ 干净 |
| 12 | `encode-starlette-3720` | starlette | opus-5.5 | 10 | 4,023 | 3,448 | 4 | 1/1 | 6/6 | `starlette/config.py` | 空工具回合x1 |
| 13 | `encode-starlette-3721` | starlette | opus-5.5 | 24 | 13,350 | 10,523 | 4 | 1/1 | 2/2 | `starlette/middleware/base.py`, `starlette/middleware/gzip.py`, `starlette/middleware/sessions.py` | 空工具回合x1 |
| 14 | `encode-starlette-3725` | starlette | opus-5.5 | 16 | 8,553 | 6,620 | 27 | 1/1 | 15/15 | `starlette/routing.py` | ✅ 干净 |
| 15 | `encode-starlette-3736` | starlette | opus-5.5 | 14 | 12,677 | 8,175 | 30 | 1/1 | 3/3 | `starlette/schemas.py` | ✅ 干净 |
| 16 | `encode-starlette-3772` | starlette | opus-5.5 | 12 | 8,315 | 4,623 | 4 | 2/2 | 15/15 | `starlette/responses.py` | ✅ 干净 |
| 17 | `encode-starlette-3783` | starlette | opus-5.5 | 10 | 3,483 | 2,913 | 3 | 1/1 | 7/7 | `starlette/config.py` | ✅ 干净 |
| 18 | `fastapi-14490` | fastapi | ds-flash | 30 | 25,152 | 19,624 | 18 | 4/4 | 11/11 | `fastapi/_compat/v2.py` | 超长(>24k) / 空工具回合x1 |
| 19 | `fastapi-16990` | fastapi | ds-flash | 17 | 15,699 | 8,699 | 12 | 1/1 | 15/15 | `fastapi/routing.py` | ✅ 干净 |
| 20 | `mcp-python-sdk-3867` | python-sdk | opus-5.5 | 10 | 9,823 | 5,727 | 11 | 1/1 | 12/12 | `src/mcp/server/transport_security.py` | ✅ 干净 |
| 21 | `mcp-python-sdk-4083` | python-sdk | opus-5.5 | 35 | 22,262 | 18,082 | 36 | 1/1 | 15/15 | `docs/servers/completions.md`, `src/mcp/server/mcpserver/server.py` | 偏长(16k-24k) / 含文档改动 |
| 22 | `mcp-python-sdk-4086` | python-sdk | opus-5.5 | 21 | 21,882 | 11,071 | 7 | 2/2 | 15/15 | `docs/servers/structured-output.md`, `src/mcp/server/mcpserver/utilities/func_metadata.py` | 偏长(16k-24k) / 含文档改动 / 空工具回合x1 |
| 23 | `mcp-python-sdk-4088` | python-sdk | opus-5.5 | 34 | 28,670 | 17,641 | 56 | 4/4 | 10/10 | `docs/run/deploy.md`, `src/mcp/server/transport_security.py` | 超长(>24k) / 含文档改动 |
| 24 | `mcp-python-sdk-4095` | python-sdk | opus-5.5 | 13 | 6,251 | 5,237 | 4 | 1/1 | 11/11 | `docs/troubleshooting.md`, `src/mcp/server/mcpserver/resources/resource_manager.py` | 含文档改动 |
| 25 | `mcp-python-sdk-4096` | python-sdk | opus-5.5 | 35 | 34,106 | 18,623 | 17 | 1/1 | 15/15 | `src/mcp/server/auth/handlers/authorize.py`, `src/mcp/server/auth/provider.py` | 超长(>24k) |
| 26 | `mcp-python-sdk-4105` | python-sdk | opus-5.5 | 25 | 14,190 | 9,890 | 17 | 1/1 | 2/2 | `src/mcp/server/mcpserver/resources/types.py` | 空工具回合x1 |
| 27 | `mcp-python-sdk-4122` | python-sdk | opus-5.5 | 8 | 7,624 | 4,906 | 12 | 2/2 | 8/8 | `src/mcp/server/streamable_http.py` | ✅ 干净 |
| 28 | `mcp-python-sdk-4123` | python-sdk | opus-5.5 | 35 | 26,518 | 20,586 | 40 | 14/14 | 15/15 | `docs/client/index.md`, `docs/client/session-groups.md`, `docs/client/transports.md` (+5) | 超长(>24k) / 含文档改动 |
| 29 | `mcp-python-sdk-4153` | python-sdk | opus-5.5 | 8 | 4,764 | 3,375 | 2 | 1/1 | 15/15 | `src/mcp/server/_streamable_http_modern.py` | ✅ 干净 |
| 30 | `mcp-python-sdk-4158` | python-sdk | opus-5.5 | 34 | 10,360 | 10,235 | 8 | 14/14 | 15/15 | `src/mcp/server/mcpserver/prompts/base.py`, `src/mcp/server/mcpserver/resources/types.py`, `src/mcp/server/mcpserver/utilities/func_metadata.py` | ✅ 干净 |
| 31 | `mcp-python-sdk-4159` | python-sdk | opus-5.5 | 20 | 11,075 | 9,073 | 11 | 2/2 | 10/10 | `src/mcp/client/auth/oauth2.py` | 空工具回合x1 |
| 32 | `mcp-python-sdk-4163` | python-sdk | opus-5.5 | 14 | 14,529 | 6,997 | 22 | 1/1 | 13/13 | `src/mcp/server/transport_security.py` | ✅ 干净 |
| 33 | `mcp-python-sdk-4166` | python-sdk | opus-5.5 | 10 | 2,894 | 2,883 | 4 | 2/2 | 8/8 | `src/mcp/server/mcpserver/utilities/logging.py` | ✅ 干净 |
| 34 | `mcp-python-sdk-4170` | python-sdk | opus-5.5 | 16 | 9,803 | 7,288 | 14 | 1/1 | 15/15 | `src/mcp/server/_streamable_http_modern.py` | ✅ 干净 |
| 35 | `mcp-python-sdk-4173` | python-sdk | opus-5.5 | 27 | 18,265 | 10,998 | 2 | 1/1 | 15/15 | `src/mcp-types/mcp_types/_types.py` | 偏长(16k-24k) / 空工具回合x1 |
| 36 | `pydantic-pydantic-settings-1073` | pydantic-settings | opus-5.5 | 23 | 8,366 | 6,534 | 2 | 1/1 | 15/15 | `pydantic_settings/sources/providers/cli.py` | 空工具回合x1 |
| 37 | `pydantic-pydantic-settings-1074` | pydantic-settings | opus-5.5 | 33 | 24,714 | 15,779 | 1 | 2/2 | 15/15 | `pydantic_settings/sources/providers/cli.py` | 超长(>24k) |
| 38 | `pydantic-pydantic-settings-1104` | pydantic-settings | opus-5.5 | 9 | 4,365 | 3,775 | 6 | 6/6 | 15/15 | `pydantic_settings/sources/base.py` | ✅ 干净 |
| 39 | `pydantic-pydantic-settings-1128` | pydantic-settings | opus-5.5 | 7 | 2,529 | 2,521 | 4 | 1/1 | 15/15 | `pydantic_settings/sources/providers/cli.py` | ✅ 干净 |
| 40 | `pydantic-pydantic-settings-1152` | pydantic-settings | opus-5.5 | 19 | 9,120 | 7,739 | 3 | 3/3 | 15/15 | `pydantic_settings/sources/providers/cli.py` | 空工具回合x1 |
| 41 | `pydantic-pydantic-settings-1178` | pydantic-settings | opus-5.5 | 17 | 8,946 | 7,790 | 46 | 3/3 | 15/15 | `pydantic_settings/sources/providers/env.py` | ✅ 干净 |
| 42 | `pydantic-pydantic-settings-1194` | pydantic-settings | opus-5.5 | 14 | 6,305 | 5,574 | 9 | 1/1 | 15/15 | `pydantic_settings/sources/providers/env.py` | 空工具回合x1 |
| 43 | `pydantic-pydantic-settings-1204` | pydantic-settings | opus-5.5 | 13 | 10,658 | 5,790 | 1 | 1/1 | 15/15 | `pydantic_settings/sources/providers/env.py` | ✅ 干净 |
| 44 | `pydantic-pydantic-settings-1214` | pydantic-settings | opus-5.5 | 27 | 9,559 | 9,342 | 7 | 1/1 | 15/15 | `pydantic_settings/sources/base.py` | ✅ 干净 |

## 4. 未通过轨迹归档说明（不进入 SFT）

Opus 5.5 采样中未通过验收的 42 条轨迹将全部标记为 `rejected`（附失败类别）并归档至审核记录，严禁自动进入 SFT：

| 失败桶 | 数量 | 说明 |
| :--- | :---: | :--- |
| `partial_f2p_pass` | 21 | 自动归类，审核后写入 `reviews.jsonl` |
| `wrong_fix_zero_f2p` | 11 | 自动归类，审核后写入 `reviews.jsonl` |
| `p2p_regression` | 6 | 自动归类，审核后写入 `reviews.jsonl` |
| `no_patch_produced` | 4 | 自动归类，审核后写入 `reviews.jsonl` |
