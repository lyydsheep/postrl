# Stage 2 数据集扩展、人工审核与 QLoRA 微调指南

本文记录从 3 题 MVP 扩展到 7 个真实开源仓库（160 题）、完成防泄漏与防作弊加固、人工审核筛选 39 条高质量轨迹，并在云端 GPU 上微调 `Qwen/Qwen3.5-9B` 的完整流程。

![Stage 2 数据准入与云端微调流水线](assets/sft_pipeline.svg)

## 1. 跨仓库数据集构建与防泄漏

为避免模型背诵仓库源码或记住高频文件路径，训练集与盲测集采用**仓库级隔离（Repo Split）**，并用 `benchmarks/splits.json` 锁定划分哈希（`461d95d86e00`）。

| 切分 | 题量 | 仓库（各用 1 个共用容器镜像） | 用途 |
| :--- | ---: | :--- | :--- |
| `train` | 119 | `modelcontextprotocol/python-sdk` (40)、`fastapi/fastapi` (29)、`encode/starlette` (25)、`pydantic/pydantic-settings` (25) | 教师采样、人工审核与 SFT 训练 |
| `blind_test` | 41 | `pallets/click` (25)、`fastapi/typer` (11)、`Delgan/loguru` (5) | 仅用于 `v0` 与 `v1` 同口径盲测 |

每道题入库前必须通过**双阶段准入校验**：在断网容器（`--network=none`）的 `base_commit` 下，所有 `FAIL_TO_PASS` 必须失败且 `PASS_TO_PASS` 必须通过；打入官方 `gold_patch` 后，两组测试必须全部通过。

### 防泄漏审计与实战排坑

运行 `uv run postrl audit-leakage benchmarks/manifest.yaml` 检查仓库、commit、源文件路径与 3-gram Jaccard 相似度，结果保存在 [benchmarks/leakage_report.md](../benchmarks/leakage_report.md)（全部 `PASS`）。

在多仓合并阶段，我们踩过两个容易被忽略的坑并补上了工程硬防线：

1. **跨仓近重复泄漏**：`fastapi-16696` 与 `typer-2008` 虽然分属不同仓库，但源自同一上游文档/参数修复模式，3-gram 相似度高达 1.0 / 0.84。审计脚本立刻拦截并剔除了重复题。
2. **共享镜像的未来 Git 历史作弊**：多个任务共用同一基础镜像时，容器 `.git` 目录保留了合并日期之后的提交。在首轮 20 题试跑中，我们实际抓到模型执行 `git log --all` + `git show <future_commit> | git apply` 抄答案。修复方案落在 `DockerSandbox.start(strip_future_git_history=True)`：检出 `base_commit` 后立刻删除所有分支引用、reflog 与 `packed-refs`，再执行 `git gc --prune=now -q` 物理清除不可达未来对象，并用真实 Docker 回归测试锁死该边界（`tests/test_docker_sandbox.py`）。

## 2. 教师采样与全量人工审核

在干净沙盒下对全部 119 道 `train` 题完成教师轨迹采样（`Harness 0.2.0`，5 个工具接口），并逐条记录人工审核结论到 [training/reviews.jsonl](../training/reviews.jsonl)：

- **硬门禁 `is_eligible_for_sft`**：仅允许同时满足 `split == "train"`、独立容器 `resolved == True`、`regression_count == 0`、人工标记 `approved_for_sft` 的轨迹进入 SFT。
- **零失败入库**：119 条轨迹中，39 条通过测试且审核合格进入训练集；其余 80 条全部标记为 `rejected` 并归类到失败原因桶（见 [analysis/teacher_badcases.md](../analysis/teacher_badcases.md)），绝不自动回流训练。
- **题干稀疏问题定位**：FastAPI 子集 PR 描述中位数仅 210 字符，大量题目缺少复现条件导致教师模型也无法定位；后续在 `postrl mine` 中新增 `--min-issue-chars 300` 过滤后，Starlette 解决率提升至 72%。

完整统计见数据卡 [training/data_card.md](../training/data_card.md)（39 条跨 4 个仓库，SHA256 `25fa1068175b62a6`）。

## 3. 观测压缩与原生模板 Assistant-Only Loss Masking

多轮代码修复轨迹中，75% 以上 token 来自 `read_file` 和 `run_tests` 返回的工具观测输出。直接喂给模型会导致截断并让模型白学工具报错文本：

1. **头尾观测压缩**：`postrl export-sft` 默认将单条工具观测头尾截断至 3,000 字符（保留报错开头与末尾 traceback），使 39 条多轮轨迹全部落在 `16,384` 上下文窗口内。
2. **原生聊天模板训推对齐**：`training/train_qlora.py` 不做第三方格式转译，直接调用 `Qwen/Qwen3.5-9B` 自带的 `tokenizer.apply_chat_template(..., enable_thinking=False)`，与 vLLM 推理时的 `--tool-call-parser qwen3_coder --default-chat-template-kwargs '{"enable_thinking": false}'` 保持字节级一致。
3. **仅监督 Assistant 回合**：`src/postrl/training/masking.py` 将系统提示、题干、工具观测及 `<|im_start|>assistant\n<think>\n\n</think>\n\n` 引导头全部置为 `-100`，只在模型实际生成的思路和 `<tool_call>` token 上计算交叉熵损失（单测见 `tests/test_qlora_masking.py`）。

## 4. Qwen3.5-9B 混合架构 QLoRA 与云端-本地解耦

`Qwen/Qwen3.5-9B` 采用 3:1 混合架构（24 层 Gated DeltaNet 线性注意力 + 8 层全注意力 + 32 层 MLP）。如果只按传统 Qwen2/3 习惯挂 `q_proj/k_proj/v_proj/o_proj`，会漏掉 75% 的线性注意力层。因此我们在 `training/train_qlora.py` 中显式适配全部 32 层的核心投影层：

- 全注意力层：`q_proj`, `k_proj`, `v_proj`, `o_proj`
- Gated DeltaNet 层：`in_proj_qkv`, `in_proj_z`, `out_proj`（与 vLLM `Qwen3_5` LoRA `packed_modules_mapping` 对齐）
- 前馈层：`gate_proj`, `up_proj`, `down_proj`

### 训练命令（单卡 A100-40GB / RTX 4090）

```bash
# 1. 先做零显存 tokenization 与 masking 审计，确认无 0-supervised 样本
python training/train_qlora.py \
  --model /root/autodl-tmp/models/Qwen3.5-9B \
  --dataset training/sft_train.jsonl \
  --dry-run

# 2. 启动 4-bit NF4 QLoRA 微调，产出 PEFT 适配器与 training_summary.json
python training/train_qlora.py \
  --model /root/autodl-tmp/models/Qwen3.5-9B \
  --dataset training/sft_train.jsonl \
  --output-dir saves/qwen3_5-9b-postrl-v1 \
  --max-length 16384 \
  --epochs 3 \
  --lr 5e-5 \
  --grad-accum 4 \
  --lora-rank 32 \
  --lora-alpha 64
```

评测阶段采用**云端推理 + 本地沙盒解耦**方案：云端容器不支持 Docker-in-Docker，因此只负责运行 vLLM 与 LoRA 训练；本地 Mac 通过 SSH 端口转发访问云端 `localhost:8000`，复用本地已构建的 7 个断网 Colima 镜像执行 `postrl run` 与独立 pytest 验收，既保证 `v0` / `v1` 环境完全一致，也省去上传 GB 级容器镜像的时间与费用。
