# 系统架构与数据契约

本文定义 postrl Stage 0 的运行时分层、沙盒协议边界与强类型数据契约，作为后续采样、微调与盲测的统一基础。

![系统分层架构](assets/architecture.svg)

## 分层设计

postrl 将代码修复运行时拆分为三层，避免上层推理逻辑与底层执行环境耦合。

1. **Agent Loop 与 ACI 层** 负责驱动模型调用固定工具集（`search`、`read`、`edit`、`test`、`finish`）并落盘结构化轨迹。每次运行必须固定 `harness_version` 与步数预算，保证 `v0` 与 `v1` 在相同口径下对比。
2. **沙盒协议层** 定义在 `src/postrl/sandbox/base.py`。`SandboxBackend` 通过运行时可检查的 `Protocol` 统一 `start`、`exec`、`read_file`、`write_file`、`apply_patch`、`get_diff`、`close` 与上下文管理接口。`ExecResult` 与 `truncate_output` 统一命令返回格式并截断超长输出，防止单次工具输出撑爆上下文窗口。
3. **可插拔执行后端层** 实现同一 `SandboxBackend` 协议。本机开发优先使用 Docker 或 Colima，云端批量采样切换至 Modal，远端 Linux 宿主机通过 Remote SSH 接入。

该分层参考了 SWE-ReX 将 Agent 控制流与执行运行时分离的设计。Agent 无需感知底层容器引擎或部署位置。Stage 0 可以直接用内存级测试替身验证契约，Stage 1 接入本机容器或 Stage 2 扩展云端并发时无需重写采样与评测主流程。

## 核心数据契约

所有数据模型基于 Pydantic v2 构建，统一启用 `ConfigDict(extra="forbid")` 拒绝未声明字段。

| 模块路径 | 核心符号 | 职责与关键字段 |
| :--- | :--- | :--- |
| `src/postrl/schemas/task.py` | `TaskSpec`, `TaskManifest`, `load_manifest_yaml` | 从 YAML 加载任务清单，记录 `task_id`、`repo`、`base_commit`、`env_image`、`test_cmd`、`fail_to_pass`、`pass_to_pass` 与 `split`（`train` 或 `blind_test`）。 |
| `src/postrl/schemas/trajectory.py` | `Trajectory`, `StepRecord`, `EvalOutcome`, `StopReason` | 落盘单次运行的步骤序列 `steps`、`final_patch`、`stop_reason`、`model_version`、`harness_version` 与独立评测结果 `outcome`。 |
| `src/postrl/schemas/review.py` | `ReviewRecord`, `ReviewStatus`, `FailureCategory`, `is_eligible_for_sft` | 记录人工审核结论、失败分类与审核人，提供唯一的 SFT 入训门禁函数。 |
| `src/postrl/sandbox/base.py` | `SandboxConfig`, `SandboxBackend`, `ExecResult`, `truncate_output` | 定义沙盒启动参数、资源与网络限额、命令执行结果及前后保留式输出截断函数。 |

## 代码级硬约束

以下安全与数据隔离规则在解析层或门禁函数中强制执行，不依赖人工自觉遵守：

- **默认断网与资源限额**。`SandboxConfig` 默认设置 `network_disabled=True`（对应容器 `--network=none`）、`workdir="/testbed"`、`memory_limit="1g"`、`cpu_limit=1.0`、`pids_limit=128`、`default_timeout_sec=60` 与 `max_output_chars=8000`。
- **提交与任务唯一性校验**。`TaskSpec.base_commit` 与 `SandboxConfig.base_commit` 必须是 40 位小写十六进制 SHA。`TaskSpec.fail_to_pass` 至少包含 1 条测试用例，`TaskManifest` 拒绝重复的 `task_id`。
- **评测结果与步骤序列一致**。`EvalOutcome` 在 `resolved=True` 时强制要求 `patch_applied=True`、`f2p_passed == f2p_total`、`p2p_passed == p2p_total` 且 `regression_count == 0`，且通过数不能大于总数。`Trajectory` 要求 `steps` 的 `step_index` 从 `0` 起连续递增。
- **盲测禁止入训**。`ReviewRecord` 拒绝将 `split="blind_test"` 的记录设为 `ReviewStatus.APPROVED_FOR_SFT`。设为 `approved_for_sft` 时还必须提供非空 `reviewer` 且 `failure_categories` 为空。
- **SFT 单点门禁**。`is_eligible_for_sft(trajectory, review)` 仅在 `run_id` 与 `task_id` 一致、两者 `split` 均为 `train`、`trajectory.outcome.resolved` 为 `True` 且 `review.status == ReviewStatus.APPROVED_FOR_SFT` 时返回 `True`。未通过门禁的失败轨迹按 `FailureCategory` 分类留存，不自动入训。

## 目录结构与本地验证

Stage 0 仓库结构如下：

```text
postrl/
├── README.md
├── pyproject.toml
├── uv.lock
├── docs/
│   ├── 00_architecture.md
│   └── assets/
│       ├── architecture.excalidraw
│       ├── architecture.svg
│       ├── pipeline.excalidraw
│       └── pipeline.svg
├── src/postrl/
│   ├── __init__.py
│   ├── sandbox/
│   │   ├── __init__.py
│   │   └── base.py
│   └── schemas/
│       ├── __init__.py
│       ├── review.py
│       ├── task.py
│       └── trajectory.py
└── tests/
    ├── test_sandbox_contract.py
    └── test_schemas.py
```

`tests/test_schemas.py` 覆盖任务清单解析、评测一致性、审核约束与 SFT 门禁，`tests/test_sandbox_contract.py` 覆盖 `SandboxBackend` 协议、上下文清理、配置默认值与输出截断边界。在仓库根目录执行以下命令完成本地验证：

```bash
uv sync --extra dev
uv run pytest -v
uv run ruff check .
```
