# postrl

面向代码修复场景的 Agent 后训练工程实践，覆盖基准构建、容器沙盒、轨迹筛选、小模型 SFT、盲测对比与版本化部署回滚。

![后训练闭环流程](docs/assets/pipeline.svg)

## 核心流程

1. **基准与沙盒**。挑选许可清晰的公开纯 Python 修复任务，锁定 commit 与依赖。按依赖版本聚合环境镜像（运行时执行 `git checkout base_commit`），按仓库切分训练集与盲测集，并执行近重复泄漏检查。
2. **Baseline（`v0`）与失败分析**。使用固定工具集与步数预算运行未微调小模型，落盘结构化轨迹，对失败案例分类。
3. **轨迹筛选与 SFT（`v1`）**。仅保留通过沙盒测试（`FAIL_TO_PASS` 与 `PASS_TO_PASS`）且人工审核通过的轨迹，进行 LoRA 微调，保存数据卡、配置与模型版本。
4. **同口径盲测**。在未参与训练与调参的盲测集上对比 `v0` 与 `v1`，保证每项统计指标均可回查至具体 `.patch` 与测试日志。
5. **部署、失败回流与回滚**。部署版本化服务并执行新任务。失败样本仅进入待审核队列（不自动入训），完成并记录一次 `v1` 回滚至 `v0` 的演练。

## 约束

- **禁止宿主机无隔离执行**。所有模型生成代码必须在断网、限资源的容器沙盒中运行。
- **盲测严格隔离**。盲测集不参与提示词调优、轨迹采样或训练。
- **失败不自动入训**。线上或新任务失败轨迹必须经过测试验证与人工审核，才能进入后续训练候选。

## 里程碑

| 阶段 | 目标 | 状态 | 文档 |
| :--- | :--- | :--- | :--- |
| Stage 0 | 仓库初始化、沙盒方案选型、核心 Schema 与协议契约 | 已完成 | [系统架构与数据契约](docs/00_architecture.md) |
| Stage 1 | 3 题最小闭环 MVP（沙盒实现 + Agent Harness + 轨迹落盘 + 独立验收） | 已完成 | [Stage 1 最小闭环运行指南](docs/01_mvp_pipeline.md) |
| Stage 2 | 7 仓 160 题（119 训 / 41 盲测）、防泄漏与防作弊加固、119 条人工审核（39 条入训）与 `Qwen3.5-9B` QLoRA SFT | 已完成 | [Stage 2 数据集与微调指南](docs/02_dataset_and_sft.md) |
| Stage 3 | 41 题同口径盲测对比、归因分析、版本化部署、失败队列与真实 `v1 -> v0` 回滚演练 | 已完成 | [Stage 3 盲测、部署与回滚](docs/03_eval_deploy_rollback.md) |

## 实验结果摘要（`Qwen/Qwen3.5-9B`，41 题三仓盲测）

| 指标 | `v0` 基线 | `v1` QLoRA（39 条） | 关键发现 |
| :--- | :---: | :---: | :--- |
| 41 题盲测解决率 | **10/41 (24.4%)** | 4/41 (9.8%) | `v1` 触发盲测退化门禁，真实回滚至 `v0` |
| 无上下文溢出完成率 | 34/41（6 次 400） | **40/41**（1 次 400） | 多轮上下文稳定性提升 |
| 幻觉工具名调用 | 6 次 | **0 次** | 工具格式对齐完全生效 |
| 空思考（`thought == ""`）率 | 21.1% | **99.6%** | 根因：39 条 SFT 数据中 84.5% 步骤无显式思维链，微调压制了规划习惯 |

## 核心交付物索引

1. **分阶段教程与架构图**：[00_architecture.md](docs/00_architecture.md)、[01_mvp_pipeline.md](docs/01_mvp_pipeline.md)、[02_dataset_and_sft.md](docs/02_dataset_and_sft.md)、[03_eval_deploy_rollback.md](docs/03_eval_deploy_rollback.md)（配图见 `docs/assets/`）
2. **任务与划分清单**：[benchmarks/manifest.yaml](benchmarks/manifest.yaml)（160 题）、[benchmarks/splits.json](benchmarks/splits.json)
3. **隔离容器沙盒**：`docker/`（7 个断网镜像 Dockerfile）、`src/postrl/sandbox/`（含未来 git 历史物理清除防作弊）
4. **基线与微调评测产物**：[evaluation/blind_eval_report.md](evaluation/blind_eval_report.md)（逐题可回查至 `evaluation/artifacts/{v0,v1}/<task_id>/`）
5. **数据卡与防泄漏报告**：[training/data_card.md](training/data_card.md)、[benchmarks/leakage_report.md](benchmarks/leakage_report.md)、[training/reviews.jsonl](training/reviews.jsonl)
6. **训练脚本与运行摘要**：[training/train_qlora.py](training/train_qlora.py)（含 248k 词表稀疏 `lm_head` 显存优化）、[training/training_summary_v1.json](training/training_summary_v1.json)
7. **部署清单、失败队列与回滚记录**：[deploy/service_manifest.yaml](deploy/service_manifest.yaml)、[deploy/feedback_queue.jsonl](deploy/feedback_queue.jsonl)、[deploy/rollback_drill_v1_to_v0.md](deploy/rollback_drill_v1_to_v0.md)

## 本地验证

在仓库根目录运行以下命令安装依赖、执行全套测试并校验 3 题 MVP 清单：

```bash
uv sync --extra dev
uv run pytest -v
uv run ruff check .
uv run postrl verify-manifest benchmarks/mvp_manifest.yaml
```

## 文档与配图规范

- 文档遵循 Google 技术文档风格，使用短句、主动语态与清晰结构。
- 配图采用 Excalidraw 风格，可编辑源文件（`.excalidraw`）与导出图（`.svg`）存放在 `docs/assets/`。
