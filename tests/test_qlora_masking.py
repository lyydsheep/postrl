from __future__ import annotations

from typing import Any

import pytest

from postrl.training.masking import (
    IGNORE_INDEX,
    build_assistant_only_labels,
    normalize_messages_for_chat_template,
)


def _fake_render_ids(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    add_generation_prompt: bool,
) -> list[int]:
    """Deterministic byte-level fake chat template mirroring ChatML structure."""
    chunks: list[str] = []
    if tools:
        chunks.append(f"<tools>{len(tools)}</tools>\n")
    for msg in messages:
        role = msg["role"]
        content = msg.get("content", "")
        tc = msg.get("tool_calls")
        body = content
        if tc:
            body += f"<tool_call>{tc[0]['function']['name']}</tool_call>"
        chunks.append(f"<|im_start|>{role}\n{body}<|im_end|>\n")
    if add_generation_prompt:
        chunks.append("<|im_start|>assistant\n")
    text = "".join(chunks)
    return [ord(ch) for ch in text]


def test_build_assistant_only_labels_masks_system_user_and_tool_turns() -> None:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "ISSUE"},
        {
            "role": "assistant",
            "content": "THINK1",
            "tool_calls": [{"function": {"name": "read_file", "arguments": "{}"}}],
        },
        {"role": "tool", "name": "read_file", "content": "FILE_OBS"},
        {
            "role": "assistant",
            "content": "THINK2",
            "tool_calls": [{"function": {"name": "finish", "arguments": "{}"}}],
        },
        {"role": "tool", "name": "finish", "content": "DONE_OBS"},
    ]
    tools = [{"type": "function", "function": {"name": "read_file"}}]

    masked = build_assistant_only_labels(messages, tools, _fake_render_ids, max_length=2048)
    assert masked.truncated is False
    assert masked.total_tokens == len(masked.input_ids) == len(masked.labels)

    supervised_text = "".join(chr(tok) for tok in masked.labels if tok != IGNORE_INDEX)
    assert "THINK1<tool_call>read_file</tool_call><|im_end|>\n" in supervised_text
    assert "THINK2<tool_call>finish</tool_call><|im_end|>\n" in supervised_text
    assert "SYS" not in supervised_text
    assert "ISSUE" not in supervised_text
    assert "FILE_OBS" not in supervised_text
    assert "DONE_OBS" not in supervised_text
    assert "<tools>" not in supervised_text


def test_build_assistant_only_labels_truncates_to_max_length() -> None:
    messages = [
        {"role": "user", "content": "A" * 50},
        {"role": "assistant", "content": "B" * 50},
    ]
    masked = build_assistant_only_labels(messages, [], _fake_render_ids, max_length=40)
    assert masked.truncated is True
    assert masked.total_tokens == 40
    assert len(masked.input_ids) == 40
    assert len(masked.labels) == 40


def test_build_assistant_only_labels_validates_inputs() -> None:
    with pytest.raises(ValueError, match="max_length"):
        build_assistant_only_labels(
            [{"role": "user", "content": "x"}],
            [],
            _fake_render_ids,
            max_length=0,
        )
    with pytest.raises(ValueError, match="empty"):
        build_assistant_only_labels([], [], _fake_render_ids)


def test_normalize_messages_for_chat_template_parses_json_arguments() -> None:
    msgs = [
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "1",
                    "type": "function",
                    "function": {"name": "read", "arguments": '{"a": 1}'},
                }
            ],
        },
    ]
    out = normalize_messages_for_chat_template(msgs)
    assert out[1]["tool_calls"][0]["function"]["arguments"] == {"a": 1}
    # Original input is not mutated
    assert isinstance(msgs[1]["tool_calls"][0]["function"]["arguments"], str)

