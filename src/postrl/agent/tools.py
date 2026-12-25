from __future__ import annotations

import shlex
from typing import Any

from pydantic import BaseModel, ConfigDict

from postrl.sandbox.base import SandboxBackend
from postrl.schemas.trajectory import ToolCall

_MAX_EDIT_READ_LINES = 100_000

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "Search for a literal string across files in the repository.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Literal string to search for."},
                    "path": {
                        "type": "string",
                        "description": "Directory or file path to search in.",
                        "default": "src",
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a line range from a file with 1-indexed line numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the file to read."},
                    "start_line": {
                        "type": "integer",
                        "description": "First line to read (1-indexed, inclusive).",
                        "default": 1,
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "Last line to read (1-indexed, inclusive).",
                        "default": 200,
                    },
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace an exact unique substring in a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the file to edit."},
                    "old_text": {
                        "type": "string",
                        "description": "Exact existing text to replace (must occur exactly once).",
                    },
                    "new_text": {"type": "string", "description": "Replacement text."},
                },
                "required": ["path", "old_text", "new_text"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_tests",
            "description": "Execute a test command inside the sandbox.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cmd": {"type": "string", "description": "Shell command to run tests."},
                },
                "required": ["cmd"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Signal that the fix is complete and verified.",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "Brief summary of the fix and verification.",
                        "default": "",
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
]


class ToolDispatchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observation: str
    exit_code: int | None = None
    truncated: bool = False
    finished: bool = False


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_allowed_keys(args: dict[str, Any], allowed: set[str], tool_name: str) -> str | None:
    extra = sorted(set(args) - allowed)
    if extra:
        return f"Error: unexpected argument(s) for {tool_name}: {', '.join(extra)}"
    return None


def _handle_search_code(sandbox: SandboxBackend, args: dict[str, Any]) -> ToolDispatchResult:
    if err := _check_allowed_keys(args, {"query", "path"}, "search_code"):
        return ToolDispatchResult(observation=err)

    query = args.get("query")
    path = args.get("path", "src")
    if not isinstance(query, str) or not query:
        return ToolDispatchResult(
            observation="Error: search_code requires a non-empty string 'query'."
        )
    if not isinstance(path, str) or not path:
        return ToolDispatchResult(
            observation="Error: search_code 'path' must be a non-empty string."
        )

    cmd = f"grep -rnF -- {shlex.quote(query)} {shlex.quote(path)}"
    res = sandbox.exec(cmd)
    if res.exit_code == 1 and not res.stdout and not res.stderr:
        observation = "No matches found."
    else:
        parts = [p for p in (res.stdout, res.stderr) if p]
        observation = "\n".join(parts) if parts else f"grep exited with code {res.exit_code}."
    return ToolDispatchResult(
        observation=observation,
        exit_code=res.exit_code,
        truncated=res.truncated,
    )


def _handle_read_file(sandbox: SandboxBackend, args: dict[str, Any]) -> ToolDispatchResult:
    if err := _check_allowed_keys(args, {"path", "start_line", "end_line"}, "read_file"):
        return ToolDispatchResult(observation=err)

    path = args.get("path")
    start_line = args.get("start_line", 1)
    end_line = args.get("end_line", 200)

    if not isinstance(path, str) or not path:
        return ToolDispatchResult(
            observation="Error: read_file requires a non-empty string 'path'."
        )
    if not _is_int(start_line) or start_line < 1:
        return ToolDispatchResult(
            observation="Error: read_file 'start_line' must be an integer >= 1."
        )
    if not _is_int(end_line) or end_line < start_line:
        return ToolDispatchResult(
            observation="Error: read_file 'end_line' must be an integer >= start_line."
        )

    try:
        raw = sandbox.read_file(path, start_line=start_line, end_line=end_line)
    except Exception as exc:
        return ToolDispatchResult(observation=f"Error reading '{path}': {exc}")

    lines = raw.splitlines()
    if not lines:
        return ToolDispatchResult(observation="(empty)")

    numbered = "\n".join(f"{start_line + idx}: {line}" for idx, line in enumerate(lines))
    return ToolDispatchResult(observation=numbered)


def _handle_edit_file(sandbox: SandboxBackend, args: dict[str, Any]) -> ToolDispatchResult:
    if err := _check_allowed_keys(args, {"path", "old_text", "new_text"}, "edit_file"):
        return ToolDispatchResult(observation=err)

    path = args.get("path")
    old_text = args.get("old_text")
    new_text = args.get("new_text")

    if not isinstance(path, str) or not path:
        return ToolDispatchResult(
            observation="Error: edit_file requires a non-empty string 'path'."
        )
    if not isinstance(old_text, str) or not old_text:
        return ToolDispatchResult(
            observation="Error: edit_file requires a non-empty string 'old_text'."
        )
    if not isinstance(new_text, str):
        return ToolDispatchResult(observation="Error: edit_file requires a string 'new_text'.")

    try:
        content = sandbox.read_file(path, 1, _MAX_EDIT_READ_LINES)
    except Exception as exc:
        return ToolDispatchResult(observation=f"Error reading '{path}' for edit: {exc}")

    matches = content.count(old_text)
    if matches == 0:
        return ToolDispatchResult(
            observation=(
                f"Error: old_text not found in '{path}'. "
                "Read the file first and verify exact text and indentation."
            )
        )
    if matches > 1:
        return ToolDispatchResult(
            observation=(
                f"Error: old_text matched {matches} times in '{path}'. "
                "Provide more surrounding context so old_text matches exactly once."
            )
        )

    updated = content.replace(old_text, new_text, 1)
    if updated and not updated.endswith("\n"):
        updated += "\n"

    try:
        sandbox.write_file(path, updated)
    except Exception as exc:
        return ToolDispatchResult(observation=f"Error writing '{path}': {exc}")

    return ToolDispatchResult(observation=f"Successfully edited '{path}'.")


def _handle_run_tests(sandbox: SandboxBackend, args: dict[str, Any]) -> ToolDispatchResult:
    if err := _check_allowed_keys(args, {"cmd"}, "run_tests"):
        return ToolDispatchResult(observation=err)

    cmd = args.get("cmd")
    if not isinstance(cmd, str) or not cmd.strip():
        return ToolDispatchResult(observation="Error: run_tests requires a non-empty string 'cmd'.")

    res = sandbox.exec(cmd)
    parts = [f"exit_code: {res.exit_code}"]
    if res.timed_out:
        parts.append("timed_out: true")
    if res.stdout:
        parts.append(f"stdout:\n{res.stdout}")
    if res.stderr:
        parts.append(f"stderr:\n{res.stderr}")
    return ToolDispatchResult(
        observation="\n".join(parts),
        exit_code=res.exit_code,
        truncated=res.truncated,
    )


def _handle_finish(args: dict[str, Any]) -> ToolDispatchResult:
    if err := _check_allowed_keys(args, {"summary"}, "finish"):
        return ToolDispatchResult(observation=err)

    summary = args.get("summary", "")
    if not isinstance(summary, str):
        return ToolDispatchResult(observation="Error: finish 'summary' must be a string.")
    return ToolDispatchResult(observation=summary or "Finished.", finished=True)


def dispatch_tool(sandbox: SandboxBackend, tool_call: ToolCall) -> ToolDispatchResult:
    args = tool_call.arguments
    if "__parse_error__" in args:
        return ToolDispatchResult(
            observation=(
                f"Error: failed to parse arguments for tool '{tool_call.name}': "
                f"{args['__parse_error__']}"
            )
        )

    if tool_call.name == "search_code":
        return _handle_search_code(sandbox, args)
    if tool_call.name == "read_file":
        return _handle_read_file(sandbox, args)
    if tool_call.name == "edit_file":
        return _handle_edit_file(sandbox, args)
    if tool_call.name == "run_tests":
        return _handle_run_tests(sandbox, args)
    if tool_call.name == "finish":
        return _handle_finish(args)

    return ToolDispatchResult(
        observation=(
            f"Error: unknown tool '{tool_call.name}'. "
            "Available tools: search_code, read_file, edit_file, run_tests, finish."
        )
    )
