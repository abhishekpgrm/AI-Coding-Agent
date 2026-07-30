"""
File-system and shell tools that the AI agent can invoke.

Each tool is a plain Python function decorated with metadata so the LLM
knows the function signature (name, description, parameters).
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

# ── Tool registry (populated by the @tool decorator) ────────────
TOOL_REGISTRY: dict[str, dict[str, Any]] = {}


def tool(description: str, parameters: dict):
    """Decorator that registers a function as an agent tool."""
    def decorator(func):
        TOOL_REGISTRY[func.__name__] = {
            "function": func,
            "description": description,
            "parameters": parameters,
        }
        return func
    return decorator


# ─────────────────────────────────────────────────────────────────
# Tool implementations
# ─────────────────────────────────────────────────────────────────

@tool(
    description="List all files and directories at the given path. Returns a structured listing showing files vs directories.",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Absolute or relative path to the directory to list.",
            }
        },
        "required": ["path"],
    },
)
def list_directory(path: str) -> str:
    """List contents of a directory."""
    target = Path(path)
    if not target.exists():
        return f"Error: Path '{path}' does not exist."
    if not target.is_dir():
        return f"Error: '{path}' is not a directory."

    entries: list[str] = []
    for entry in sorted(target.iterdir()):
        if entry.name.startswith("."):
            continue  # skip hidden files like .git
        kind = "DIR " if entry.is_dir() else "FILE"
        size = ""
        if entry.is_file():
            size = f" ({entry.stat().st_size} bytes)"
        entries.append(f"  {kind}  {entry.name}{size}")

    return f"Contents of {path}:\n" + "\n".join(entries) if entries else f"{path} is empty."


@tool(
    description="Read the complete contents of a file. Returns the file text with line numbers.",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Path to the file to read.",
            }
        },
        "required": ["path"],
    },
)
def read_file(path: str) -> str:
    """Read a file and return its contents with line numbers."""
    target = Path(path)
    if not target.exists():
        return f"Error: File '{path}' does not exist."
    if not target.is_file():
        return f"Error: '{path}' is not a file."

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"Error: '{path}' is not a text file."

    lines = content.splitlines()
    numbered = [f"{i + 1:4d} | {line}" for i, line in enumerate(lines)]
    return f"File: {path}  ({len(lines)} lines)\n" + "\n".join(numbered)


@tool(
    description="Write or overwrite a file with the given content. Parent directories are created automatically.",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Path to the file to write.",
            },
            "content": {
                "type": "string",
                "description": "The full content to write to the file.",
            },
        },
        "required": ["path", "content"],
    },
)
def write_file(path: str, content: str) -> str:
    """Write content to a file, creating parent dirs if needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    line_count = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
    return f"Successfully wrote {line_count} lines to {path}"


@tool(
    description=(
        "Search for a text pattern (regex) in all files under a directory. "
        "Returns matching file names and the matching lines."
    ),
    parameters={
        "type": "object",
        "properties": {
            "directory": {
                "type": "string",
                "description": "Directory to search in.",
            },
            "pattern": {
                "type": "string",
                "description": "Regex pattern to search for.",
            },
            "file_glob": {
                "type": "string",
                "description": "Optional glob to filter files, e.g. '*.js'. Defaults to all files.",
            },
        },
        "required": ["directory", "pattern"],
    },
)
def search_in_files(directory: str, pattern: str, file_glob: str = "*") -> str:
    """Grep-like search across files in a directory."""
    target = Path(directory)
    if not target.is_dir():
        return f"Error: '{directory}' is not a directory."

    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error as e:
        return f"Error: Invalid regex pattern: {e}"

    results: list[str] = []
    for fpath in sorted(target.rglob(file_glob)):
        if fpath.is_file() and ".git" not in fpath.parts:
            try:
                lines = fpath.read_text(encoding="utf-8").splitlines()
            except (UnicodeDecodeError, PermissionError):
                continue
            for i, line in enumerate(lines, 1):
                if regex.search(line):
                    rel = fpath.relative_to(target)
                    results.append(f"  {rel}:{i}  {line.strip()}")
                    if len(results) >= 50:
                        results.append("  ... (results truncated)")
                        return "Search results:\n" + "\n".join(results)

    return "Search results:\n" + "\n".join(results) if results else "No matches found."


@tool(
    description="Run a shell command and return its stdout and stderr. Use for commands like 'npm install', 'node -c file.js', etc.",
    parameters={
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The shell command to run.",
            },
            "cwd": {
                "type": "string",
                "description": "Working directory. Defaults to current directory.",
            },
        },
        "required": ["command"],
    },
)
def run_command(command: str, cwd: str | None = None) -> str:
    """Execute a shell command and return output."""
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=cwd or None,
        )
        output_parts: list[str] = []
        if result.stdout:
            output_parts.append(f"STDOUT:\n{result.stdout}")
        if result.stderr:
            output_parts.append(f"STDERR:\n{result.stderr}")
        output_parts.append(f"Exit code: {result.returncode}")
        return "\n".join(output_parts)
    except subprocess.TimeoutExpired:
        return "Error: Command timed out after 60 seconds."
    except Exception as e:
        return f"Error running command: {e}"


# ─────────────────────────────────────────────────────────────────
# Helper: build Gemini-compatible tool declarations
# ─────────────────────────────────────────────────────────────────

def get_tool_declarations() -> list[dict]:
    """Return tool declarations in the format expected by Gemini function calling."""
    declarations = []
    for name, meta in TOOL_REGISTRY.items():
        declarations.append({
            "name": name,
            "description": meta["description"],
            "parameters": meta["parameters"],
        })
    return declarations


def execute_tool(name: str, arguments: dict) -> str:
    """Execute a registered tool by name with the given arguments."""
    if name not in TOOL_REGISTRY:
        return f"Error: Unknown tool '{name}'"
    func = TOOL_REGISTRY[name]["function"]
    try:
        return func(**arguments)
    except TypeError as e:
        return f"Error calling tool '{name}': {e}"
    except Exception as e:
        return f"Error in tool '{name}': {e}"
