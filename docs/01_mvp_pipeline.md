# Stage 1 最小闭环运行指南

本文记录基于 `modelcontextprotocol/python-sdk` 的 3 题最小闭环（Stage 1），涵盖共用环境镜像构建、双阶段准入校验、Agent 采样与独立容器验收。

## 任务与共用环境镜像

Stage 1 选取 `modelcontextprotocol/python-sdk` 在 2026 年 12 月 18 日至 19 日合并到 `main` 分支的 3 条真实修复 PR，统一共享一个环境镜像 `postrl-env/mcp-python-sdk:v1`。

| task_id | PR | 切分 | 修改模块 | 验收测试 |
| :--- | :--- | :--- | :--- | :--- |
| `mcp-python-sdk-4163` | `#4163` | `train` | `src/mcp/server/transport_security.py` | `tests/server/test_transport_security.py` |
| `mcp-python-sdk-4160` | `#4160` | `train` | `src/mcp/shared/jsonrpc_dispatcher.py` | `tests/shared/test_jsonrpc_dispatcher.py` |
| `mcp-python-sdk-4170` | `#4170` | `blind_test` | `src/mcp/server/_streamable_http_modern.py` | `tests/server/test_streamable_http_modern.py` |

[docker/mcp-python-sdk.Dockerfile](../docker/mcp-python-sdk.Dockerfile) 将虚拟环境安装到 `/opt/venv`（仓库目录 `/testbed` 之外），并以 `--depth 150` 克隆完整对象。容器启动后在断网状态（`--network=none`）下执行 `git reset --hard && git clean -fdx && git checkout --force <base_commit>`，既不破坏依赖环境，也无需外网拉取 git 对象。

## 构建镜像与准入校验

1. 启动本机 Docker 或 Colima 后，构建共用环境镜像：

```bash
docker build -t postrl-env/mcp-python-sdk:v1 -f docker/mcp-python-sdk.Dockerfile docker
```

2. 运行双阶段准入校验，确认每道题在 `base_commit` 下 `FAIL_TO_PASS` 全挂且 `PASS_TO_PASS` 全过，打入 `gold_patch` 后全部通过：

```bash
uv run postrl verify-manifest benchmarks/mvp_manifest.yaml
```

预期输出包含 3 行 `[PASS]`：

```text
[PASS] mcp-python-sdk-4163 base(f2p=0/1, p2p=3/3) gold(resolved=True, f2p=1/1, p2p=3/3)
[PASS] mcp-python-sdk-4160 base(f2p=0/1, p2p=3/3) gold(resolved=True, f2p=1/1, p2p=3/3)
[PASS] mcp-python-sdk-4170 base(f2p=0/1, p2p=3/3) gold(resolved=True, f2p=1/1, p2p=3/3)
```

## 运行 Agent 闭环与独立验收

`src/postrl/agent/` 通过 5 个确定性工具（`search_code`、`read_file`、`edit_file`、`run_tests`、`finish`）与 `SandboxBackend` 交互，不直接调用任何 `docker` 命令。Agent 交卷后，`src/postrl/evaluation/evaluator.py` 启动第二个全新容器，先还原 `tests/` 目录防止改测试作弊，再打入 `model_patch` 与官方 `test_patch` 跑 pytest 并解析 JUnit XML。

使用任意兼容 OpenAI Chat Completions 的接口即可驱动真实采样与验收（默认仅运行 `train` 切分，避免触碰 `blind_test`）：

```bash
export OPENAI_API_KEY="your-api-key"
uv run postrl run benchmarks/mvp_manifest.yaml \
  --split train \
  --model qwen-plus \
  --base-url https://dashscope.aliyuncs.com/compatible-mode/v1 \
  --max-steps 15 \
  --output-dir runs/mvp
```

运行完成后，输出目录包含以下可追溯产物：

- `runs/mvp/trajectories.jsonl` 记录每题的完整步骤、token、耗时、`final_patch` 与 `EvalOutcome`。
- `runs/mvp/artifacts/<task_id>/patch.diff` 与 `test.log` 保存逐题补丁与原始 pytest 日志。
- `runs/mvp/summary.json` 汇总解决率、步数、回归数与产物路径。

## 本地自动化回归

运行全套单测、真实 Colima 容器集成测试与端到端闭环测试（无 API Key 也可完整验证）：

```bash
uv sync --extra dev
uv run pytest -v
uv run ruff check .
```
