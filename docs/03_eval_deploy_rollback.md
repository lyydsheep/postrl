# Stage 3 盲测对比、部署验证与 `v1 -> v0` 回滚演练

本文记录 `Qwen/Qwen3.5-9B` 基线（`v0`）与 QLoRA 微调版（`v1`）在 41 道未见仓库盲测题上的同口径对比、线上部署验证、失败反馈入队与真实 `v1 -> v0` 回滚演练结果。

![Stage 3 盲测门禁与线上回滚流程](assets/eval_rollback.svg)

## 1. 同口径盲测对比（41 题 / 3 个未见仓库）

`v0` 与 `v1` 使用完全一致的评测配置：冻结 `Harness 0.2.0`、`temperature=0.0`、`max_steps=25`、`max_model_len=24576`、`enable_thinking=False`，所有代码执行与 pytest 验收均在本地断网 Colima 容器内完成。完整逐题记录与可点击补丁/日志见 [evaluation/blind_eval_report.md](../evaluation/blind_eval_report.md)。

| 指标 | `qwen3.5-9b-v0`（基线） | `qwen3.5-9b-v1`（39 条 QLoRA） | 变化 |
| :--- | :---: | :---: | :---: |
| 全量盲测解决率 | **10/41 (24.4%)** | **4/41 (9.8%)** | **-14.6 pp**（新修 2 / 退化 8） |
| `pallets/click` (25 题) | 5/25 (20.0%) | 2/25 (8.0%) | -12.0 pp |
| `fastapi/typer` (11 题) | 4/11 (36.4%) | 1/11 (9.1%) | -27.3 pp |
| `Delgan/loguru` (5 题) | 1/5 (20.0%) | 1/5 (20.0%) | 0.0 pp |
| 完整跑完无 API/上下文溢出 | 34/41（6 次 400 + 1 次超时） | **40/41**（仅 1 次 400） | **+6** |
| 幻觉工具名调用次数 | 6（`list` / `list_files`） | **0** | **-6** |
| 平均单题 Token 消耗 | 206,792 | **169,528** | -37,264 |

### 核心归因：为什么 Loss 降到 0.40 却在盲测上退化？

微调训练本身非常稳定（A100 40GB，采用针对 248k 词表的稀疏 `lm_head` 投影解决 OOM，3 epochs 训练 loss 从 `0.8838` 平滑降至 `0.4044`，见 [training/training_summary_v1.json](../training/training_summary_v1.json)）。但在回查逐轮轨迹后，我们定位到了清晰的机制性根因——**静默教师导致的思维链抑制（Silent-Teacher CoT Suppression）**：

| 行为指标 | SFT 训练集（39 条） | `v0` 盲测 | `v1` 盲测 |
| :--- | :---: | :---: | :---: |
| 空思考（`thought == ""`）占比 | **84.5%** (500/592) | 21.1% (171/810) | **99.6%** (964/968) |
| `search_code` 调用总数 | — | 288 | **578**（翻倍） |
| `edit_file` 调用总数 | — | 45 | **23**（减半） |
| 最终空补丁（未动手改代码） | — | 11/34 (32.4%) | **31/40 (77.5%)** |

1. 39 条训练轨迹中有 38 条来自内部推理型教师模型，其推理过程不输出在 assistant `content` 中，导致训练数据里 84.5% 的步骤表现为“零思考直接调工具”。
2. 学生模型在关闭原生 `<think>` 模式下微调后，学到了严格的工具格式规范（0 幻觉工具、上下文溢出从 6 次降为 1 次），但同时也把原版 `Qwen3.5-9B` 在调用工具前的自然语言规划习惯压制到了几乎为零（空思考率从 21.1% 飙升至 99.6%），从而在未见仓库上陷入盲目 `search_code` 循环、迟迟不敢 `edit_file`。
3. 这一实测结果直接印证了本项目的核心工程原则：**不能靠训练 loss 下降决定上线，必须依靠冻结盲测拦截退化并触发真实回滚。**

## 2. 版本化部署与真实 `v1 -> v0` 回滚演练

云端 vLLM 通过 `--enable-lora` 在同一服务进程内同时托管 `qwen3.5-9b-v0`（基座）与 `qwen3.5-9b-v1`（LoRA），线上路由由 [deploy/service_manifest.yaml](../deploy/service_manifest.yaml) 声明。

我们在真实运行中的云端服务与本地断网沙盒上执行了完整演练（脚本见 [scripts/verify_deploy_drill.py](../scripts/verify_deploy_drill.py)，完整记录见 [deploy/rollback_drill_v1_to_v0.md](../deploy/rollback_drill_v1_to_v0.md)）：

1. **上线探测与失败入队（`09:00:02Z`）**：路由指向 `qwen3.5-9b-v1`，`/v1/models` 健康检查与工具探测通过（`585 ms`）；执行未见任务 `typer-2005` 失败（`0/1` F2P），系统自动写入 [deploy/feedback_queue.jsonl](../deploy/feedback_queue.jsonl)（`status=pending`），受 `is_eligible_for_sft` 硬门禁保护，不会自动进入训练集。
2. **执行版本回滚（`09:00:45Z`）**：将 `deploy/service_manifest.yaml` 的 `routing.active_model` 从 `qwen3.5-9b-v1` 切回 `qwen3.5-9b-v0`，并把 `v1` 状态标记为 `rolled_back`。
3. **回滚恢复验收（`09:00:50Z`）**：重新探测线上端点确认 `active_model=qwen3.5-9b-v0` 健康响应，复测同一任务 `typer-2005` 恢复通过（`resolved=True`, `1/1` F2P, `15/15` P2P）。从失败发现到回滚恢复仅耗时 **48 秒**。

## 3. 下一轮（`v2`）迭代改进方向

基于 `v1` 的归因证据，后续 `v2` 只需做三项精准改动即可预期显著正收益：

1. **保留显式规划思维链**：采样时保留教师模型的 `reasoning_content`（开启 `Qwen3.5` 原生 `<think>` 模式训推对齐），或在 `content` 中要求每步工具调用前输出 1–2 句明确假设与计划，杜绝“静默调工具”数据污染。
2. **扩充多仓样本规模**：将审核通过的 SFT 轨迹从 39 条扩展到 100–150 条，并平衡 `click`-like CLI 工具与 Web 框架的任务分布。
3. **降低 LoRA 学习率并监控思维链占比**：采用更温和的 `lr=2e-5` / `epochs=2`，在盲测上线门禁中同时检查解决率与 `edit_file` / `finish` 行为分布。
