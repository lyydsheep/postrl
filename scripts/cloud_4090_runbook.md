# Cloud GPU Runbook: Qwen3.5-9B v0 Baseline, QLoRA SFT (v1), and Blind Evaluation

This runbook runs all GPU work in a single cloud rental session (RTX 4090 24 GB or RTX 5090 / L40S, ~¥1.6–3.0/hr, ~2 hours total).
All 7 sandbox Docker containers remain on your local Mac and connect to the cloud vLLM server through an SSH tunnel—no Docker-in-Docker and no 10 GB image uploads required.

## 1. Rent a cloud GPU instance (AutoDL example)

- **GPU**: RTX 4090 / 4090D (24 GB VRAM) — or RTX 5090 (32 GB) / L40S (48 GB) for larger KV cache.
- **Image**: PyTorch 2.5+ / Python 3.11+ / CUDA 12.4+.
- **Disk**: >= 50 GB free data disk (`/root/autodl-tmp`).

Once the instance is up, note its SSH host and port (for example `region-x.seetacloud.com` and `12345`).

## 2. One-time cloud setup (~5 minutes)

Run inside the cloud GPU terminal:

```bash
cd /root/autodl-tmp
git clone https://github.com/lyydsheep/postrl.git
cd postrl

pip install -U "vllm>=0.8.5" "transformers>=4.51.0" peft bitsandbytes accelerate modelscope

# Fast domestic download of Qwen/Qwen3.5-9B (~18 GB)
modelscope download --model Qwen/Qwen3.5-9B --local_dir /root/autodl-tmp/models/Qwen3.5-9B
```

From your **local Mac**, copy the local SFT dataset (gitignored for repo hygiene) to the cloud machine:

```bash
scp -P <PORT> training/sft_train.jsonl root@<HOST>:/root/autodl-tmp/postrl/training/sft_train.jsonl
```

Verify the SHA256 matches `training/data_card.md` (`25fa1068175b...`) and dry-run tokenization:

```bash
sha256sum training/sft_train.jsonl
python training/train_qlora.py \
  --model /root/autodl-tmp/models/Qwen3.5-9B \
  --dataset training/sft_train.jsonl \
  --dry-run
```

## 3. Run `v0` baseline on `blind_test` (41 tasks)

### 3a. Start vLLM `v0` on the cloud GPU

```bash
vllm serve /root/autodl-tmp/models/Qwen3.5-9B \
  --served-model-name qwen3.5-9b-v0 \
  --host 127.0.0.1 \
  --port 8000 \
  --max-model-len 24576 \
  --gpu-memory-utilization 0.92 \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --default-chat-template-kwargs '{"enable_thinking": false}' \
  --enable-prefix-caching
```

### 3b. Open SSH tunnel and run evaluation on your local Mac

In Mac terminal #1 (keep open):

```bash
ssh -CNg -L 8000:127.0.0.1:8000 -p <PORT> root@<HOST>
```

In Mac terminal #2 (verify vLLM is reachable, then run `blind_test`):

```bash
curl -sS http://127.0.0.1:8000/v1/models

export VLLM_API_KEY=local-vllm
uv run postrl run benchmarks/manifest.yaml \
  --split blind_test \
  --resume \
  --workers 2 \
  --model qwen3.5-9b-v0 \
  --model-version qwen3.5-9b-v0 \
  --base-url http://127.0.0.1:8000/v1 \
  --api-key-env VLLM_API_KEY \
  --max-steps 25 \
  --output-dir runs/eval_qwen3_5_9b_v0
```

## 4. Train `v1` QLoRA adapter (~10–15 minutes on RTX 4090)

Stop the `v0` vLLM process (`Ctrl+C`) on the cloud GPU to free VRAM, then train:

```bash
cd /root/autodl-tmp/postrl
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

This writes the PEFT adapter and `saves/qwen3_5-9b-postrl-v1/training_summary.json`.

## 5. Serve `v1` (with `v0` still live for instant rollback) and run `blind_test`

Start vLLM serving **both** `qwen3.5-9b-v0` (base) and `qwen3.5-9b-v1` (LoRA adapter):

```bash
vllm serve /root/autodl-tmp/models/Qwen3.5-9B \
  --served-model-name qwen3.5-9b-v0 \
  --enable-lora \
  --max-lora-rank 32 \
  --lora-modules qwen3.5-9b-v1=/root/autodl-tmp/postrl/saves/qwen3_5-9b-postrl-v1 \
  --host 127.0.0.1 \
  --port 8000 \
  --max-model-len 24576 \
  --gpu-memory-utilization 0.90 \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --default-chat-template-kwargs '{"enable_thinking": false}' \
  --enable-prefix-caching
```

On your **local Mac**, run the exact same `blind_test` protocol against `qwen3.5-9b-v1`:

```bash
export VLLM_API_KEY=local-vllm
uv run postrl run benchmarks/manifest.yaml \
  --split blind_test \
  --resume \
  --workers 2 \
  --model qwen3.5-9b-v1 \
  --model-version qwen3.5-9b-v1 \
  --base-url http://127.0.0.1:8000/v1 \
  --api-key-env VLLM_API_KEY \
  --max-steps 25 \
  --output-dir runs/eval_qwen3_5_9b_v1
```

## 6. Save artifacts before shutting down the GPU

Copy the training summary (and optionally the small ~150 MB LoRA adapter) back to your Mac before terminating the cloud instance:

```bash
scp -P <PORT> root@<HOST>:/root/autodl-tmp/postrl/saves/qwen3_5-9b-postrl-v1/training_summary.json training/training_summary_v1.json
scp -P <PORT> -r root@<HOST>:/root/autodl-tmp/postrl/saves/qwen3_5-9b-postrl-v1 saves/
```
