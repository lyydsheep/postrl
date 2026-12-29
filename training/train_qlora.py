#!/usr/bin/env python3
"""QLoRA SFT training script for Qwen/Qwen3.5-9B on postrl multi-turn tool trajectories.

Uses the model's native ``tokenizer.apply_chat_template(..., enable_thinking=False)``
with exact assistant-only loss masking so training and vLLM serving share the exact same
chat and tool-call format.

Target hardware: single RTX 4090 (24 GB VRAM) via 4-bit NF4 QLoRA + gradient checkpointing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

# Allow running directly on a cloud GPU without installing the full postrl package.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))

from postrl.training.masking import (  # noqa: E402
    IGNORE_INDEX,
    build_assistant_only_labels,
    normalize_messages_for_chat_template,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train Qwen3.5-9B QLoRA adapter on postrl SFT JSONL."
    )
    parser.add_argument("--model", default="Qwen/Qwen3.5-9B", help="Model ID or local path.")
    parser.add_argument("--dataset", default="training/sft_train.jsonl", help="SFT JSONL path.")
    parser.add_argument(
        "--output-dir",
        default="saves/qwen3_5-9b-postrl-v1",
        help="Adapter output dir.",
    )
    parser.add_argument("--max-length", type=int, default=16384, help="Max token sequence length.")
    parser.add_argument("--epochs", type=float, default=3.0)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--grad-accum", type=int, default=4)
    parser.add_argument("--lora-rank", type=int, default=32)
    parser.add_argument("--lora-alpha", type=int, default=64)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-4bit", action="store_true", help="Use full BF16 LoRA (48 GB+ GPU).")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only tokenize and audit assistant-only masking; skip model loading and training.",
    )
    return parser.parse_args()


def _load_examples(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped:
            rows.append(json.loads(stripped))
    if not rows:
        raise RuntimeError(f"No rows found in {path}")
    return rows


def _make_render_ids(tokenizer: Any):
    def _render(
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        add_generation_prompt: bool,
    ) -> list[int]:
        rendered = tokenizer.apply_chat_template(
            normalize_messages_for_chat_template(messages),
            tools=tools or None,
            tokenize=True,
            add_generation_prompt=add_generation_prompt,
            enable_thinking=False,
        )
        if isinstance(rendered, Mapping) or hasattr(rendered, "input_ids"):
            rendered = rendered["input_ids"]
        if hasattr(rendered, "tolist"):
            rendered = rendered.tolist()
        if rendered and isinstance(rendered[0], list):
            rendered = rendered[0]
        return [int(x) for x in rendered]

    return _render


def main() -> int:
    args = _parse_args()
    dataset_path = Path(args.dataset)
    output_dir = Path(args.output_dir)
    dataset_sha256 = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    raw_rows = _load_examples(dataset_path)

    import torch
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        Trainer,
        TrainingArguments,
    )

    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    render_ids = _make_render_ids(tokenizer)
    tokenized_records: list[dict[str, list[int]]] = []
    truncated_count = 0
    total_toks: list[int] = []
    sup_toks: list[int] = []

    for row in raw_rows:
        masked = build_assistant_only_labels(
            row["messages"],
            row.get("tools", []),
            render_ids,
            max_length=args.max_length,
        )
        if masked.supervised_tokens == 0:
            raise RuntimeError(
                f"Zero supervised assistant tokens for task={row.get('task_id')}; "
                "check chat template alignment."
            )
        truncated_count += int(masked.truncated)
        total_toks.append(masked.total_tokens)
        sup_toks.append(masked.supervised_tokens)
        tokenized_records.append(
            {
                "input_ids": masked.input_ids,
                "attention_mask": [1] * len(masked.input_ids),
                "labels": masked.labels,
            }
        )

    avg_tok = sum(total_toks) / len(total_toks)
    avg_sup = sum(sup_toks) / len(sup_toks)
    print(
        f"Prepared {len(tokenized_records)} examples (sha256={dataset_sha256[:12]}) | "
        f"tokens min={min(total_toks)} max={max(total_toks)} avg={avg_tok:.0f} | "
        f"supervised_avg={avg_sup:.0f} | truncated={truncated_count}",
        flush=True,
    )
    if args.dry_run:
        print("Dry run complete.")
        return 0

    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

    load_kwargs: dict[str, Any] = {
        "trust_remote_code": True,
        "dtype": torch.bfloat16,
        "attn_implementation": "sdpa",
        "device_map": "auto",
        "use_kernels": False,
    }
    if not args.no_4bit:
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )

    model = AutoModelForCausalLM.from_pretrained(args.model, **load_kwargs)
    model.config.use_cache = False
    if not args.no_4bit:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    else:
        model.gradient_checkpointing_enable()

    lora_cfg = LoraConfig(
        r=args.lora_rank,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "in_proj_qkv",
            "in_proj_z",
            "out_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    class _ListDataset(torch.utils.data.Dataset):
        def __init__(self, items: list[dict[str, list[int]]]) -> None:
            self._items = items

        def __len__(self) -> int:
            return len(self._items)

        def __getitem__(self, idx: int) -> dict[str, list[int]]:
            return self._items[idx]

    def _collate(batch: list[dict[str, list[int]]]) -> dict[str, torch.Tensor]:
        max_len = max(len(x["input_ids"]) for x in batch)
        pad_id = tokenizer.pad_token_id
        input_ids, attn_mask, labels = [], [], []
        for x in batch:
            pad_n = max_len - len(x["input_ids"])
            input_ids.append(x["input_ids"] + [pad_id] * pad_n)
            attn_mask.append(x["attention_mask"] + [0] * pad_n)
            labels.append(x["labels"] + [IGNORE_INDEX] * pad_n)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn_mask, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }

    output_dir.mkdir(parents=True, exist_ok=True)
    train_args = TrainingArguments(
        output_dir=str(output_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_steps=3,
        bf16=True,
        logging_steps=2,
        save_strategy="epoch",
        save_total_limit=2,
        optim="paged_adamw_8bit" if not args.no_4bit else "adamw_torch",
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        report_to="none",
        seed=args.seed,
        remove_unused_columns=False,
    )

    class _SparseLMLossTrainer(Trainer):
        """Project lm_head only on supervised (label != -100) positions.

        Qwen3.5 has a 248k vocabulary, so materializing dense logits over 16k tokens
        consumes ~16 GiB per copy. Selecting only supervised assistant positions (~18%)
        gives mathematically identical cross-entropy loss and gradients with ~10x less VRAM.
        """

        loss_is_scaled_for_ga = False

        def compute_loss(
            self,
            model: Any,
            inputs: dict[str, torch.Tensor],
            return_outputs: bool = False,
            num_items_in_batch: Any = None,
        ) -> Any:
            labels = inputs["labels"]
            unwrapped = self.accelerator.unwrap_model(model)
            causal_lm = unwrapped.base_model.model
            base_out = causal_lm.model(
                input_ids=inputs["input_ids"],
                attention_mask=inputs["attention_mask"],
                use_cache=False,
            )
            hidden = base_out.last_hidden_state[:, :-1, :]
            shift_labels = labels[:, 1:]
            mask = shift_labels.ne(IGNORE_INDEX)
            active_hidden = hidden[mask]
            active_labels = shift_labels[mask]
            lm_head = causal_lm.lm_head
            active_logits = lm_head(active_hidden.to(lm_head.weight.dtype)).float()
            loss = torch.nn.functional.cross_entropy(active_logits, active_labels)
            return (loss, base_out) if return_outputs else loss

    t0 = time.monotonic()
    trainer = _SparseLMLossTrainer(
        model=model,
        args=train_args,
        train_dataset=_ListDataset(tokenized_records),
        data_collator=_collate,
    )
    train_result = trainer.train()
    elapsed_sec = round(time.monotonic() - t0, 1)

    model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)

    summary = {
        "base_model": args.model,
        "dataset": str(dataset_path),
        "dataset_sha256": dataset_sha256,
        "examples": len(tokenized_records),
        "truncated_examples": truncated_count,
        "max_length": args.max_length,
        "lora_rank": args.lora_rank,
        "lora_alpha": args.lora_alpha,
        "epochs": args.epochs,
        "learning_rate": args.lr,
        "grad_accum": args.grad_accum,
        "quantization": "bf16" if args.no_4bit else "nf4_4bit",
        "elapsed_sec": elapsed_sec,
        "train_loss": float(train_result.training_loss),
        "log_history": trainer.state.log_history,
    }
    summary_path = output_dir / "training_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Saved LoRA adapter -> {output_dir} (loss={summary['train_loss']:.4f}, {elapsed_sec}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
