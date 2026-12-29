from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

IGNORE_INDEX = -100


@dataclass(frozen=True)
class MaskedExample:
    input_ids: list[int]
    labels: list[int]
    total_tokens: int
    supervised_tokens: int
    truncated: bool


def build_assistant_only_labels(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    render_ids: Callable[[list[dict[str, Any]], list[dict[str, Any]], bool], list[int]],
    *,
    max_length: int = 16384,
) -> MaskedExample:
    """Tokenize a multi-turn tool-calling trajectory with assistant-only loss masking.

    ``render_ids(prefix_messages, tools, add_generation_prompt)`` must return token IDs
    produced by the target model's native ``tokenizer.apply_chat_template``.
    Every token outside assistant turns (system, user, tool observations, and turn headers)
    is masked with ``IGNORE_INDEX`` (-100).
    """
    if max_length <= 0:
        raise ValueError("max_length must be positive")
    if not messages:
        raise ValueError("messages cannot be empty")

    full_ids = list(render_ids(messages, tools, False))
    labels = [IGNORE_INDEX] * len(full_ids)

    for idx, msg in enumerate(messages):
        if msg.get("role") != "assistant":
            continue
        prefix_ids = render_ids(messages[:idx], tools, True)
        upto_ids = render_ids(messages[: idx + 1], tools, False)

        # Find exact span inside full_ids where assistant turn starts and ends.
        start = min(len(prefix_ids), len(full_ids))
        end = min(len(upto_ids), len(full_ids))
        if end > start:
            labels[start:end] = full_ids[start:end]

    truncated = len(full_ids) > max_length
    if truncated:
        full_ids = full_ids[:max_length]
        labels = labels[:max_length]

    supervised = sum(1 for tok in labels if tok != IGNORE_INDEX)
    return MaskedExample(
        input_ids=full_ids,
        labels=labels,
        total_tokens=len(full_ids),
        supervised_tokens=supervised,
        truncated=truncated,
    )
