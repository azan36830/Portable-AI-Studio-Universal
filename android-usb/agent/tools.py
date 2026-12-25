import os
import re
import subprocess
from pathlib import Path
from typing import Any
import httpx

WORKSPACE_DIR = Path(__file__).parent / "workspace"
WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)


def _resolve_safe_path(rel_path: str) -> Path:
    """Resolve a path inside the workspace directory, preventing directory traversal."""
    cleaned = rel_path.strip().lstrip("/")
    if not cleaned or cleaned == ".":
        return WORKSPACE_DIR.resolve()
    target = (WORKSPACE_DIR / cleaned).resolve()
    ws_resolved = WORKSPACE_DIR.resolve()
    if target != ws_resolved and ws_resolved not in target.parents:
        raise ValueError(f"Access denied: '{rel_path}' is outside the workspace.")
    return target


TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and directories inside the agent workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path inside workspace (default '.').",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read text content of a file in the workspace with line numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path."},
                    "start_line": {
                        "type": "integer",
                        "description": "1-indexed start line (optional).",
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "1-indexed end line (optional).",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path."},
                    "content": {"type": "string", "description": "Full file content."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace an exact substring in an existing workspace file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path."},
                    "old_text": {"type": "string", "description": "Exact text to replace."},
                    "new_text": {"type": "string", "description": "Replacement text."},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a text or regex pattern across files in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search text or regex."},
                    "path": {
                        "type": "string",
                        "description": "Relative directory or file to search (default '.').",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Execute a shell command inside the workspace directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run."},
                    "timeout": {
                        "type": "integer",
                        "description": "Timeout in seconds (default 30, max 120).",
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch text/HTML content from an HTTP/HTTPS URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The URL to fetch."}
                },
                "required": ["url"],
            },
        },
    },
]


def list_files(path: str = ".") -> str:
    target = _resolve_safe_path(path)
    if not target.exists():
        return f"Path not found: {path}"
    if target.is_file():
        return f"{path} ({target.stat().st_size} bytes)"
    items = []
    for entry in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if entry.name.startswith("."):
            continue
        rel = entry.relative_to(WORKSPACE_DIR)
        if entry.is_dir():
            items.append(f"[DIR]  {rel}/")
        else:
            items.append(f"[FILE] {rel} ({entry.stat().st_size} bytes)")
    return "\n".join(items) if items else "(empty directory)"


def read_file(path: str, start_line: int = 1, end_line: int = 300) -> str:
    target = _resolve_safe_path(path)
    if not target.is_file():
        return f"File not found: {path}"
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(1, start_line)
    end = min(len(lines), end_line)
    if start > len(lines):
        return f"File '{path}' only has {len(lines)} lines."
    numbered = [f"{i}: {lines[i - 1]}" for i in range(start, end + 1)]
    return "\n".join(numbered)


def write_file(path: str, content: str) -> str:
    target = _resolve_safe_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Successfully wrote {len(content)} characters to '{path}'."


def edit_file(path: str, old_text: str, new_text: str) -> str:
    target = _resolve_safe_path(path)
    if not target.is_file():
        return f"File not found: {path}"
    text = target.read_text(encoding="utf-8", errors="replace")
    count = text.count(old_text)
    if count == 0:
        return f"Error: old_text not found in '{path}'."
    if count > 1:
        return f"Error: old_text matched {count} times in '{path}'. Provide a more specific snippet."
    updated = text.replace(old_text, new_text, 1)
    target.write_text(updated, encoding="utf-8")
    return f"Successfully updated '{path}'."


def search_files(query: str, path: str = ".") -> str:
    target = _resolve_safe_path(path)
    if not target.exists():
        return f"Path not found: {path}"
    pattern = re.compile(query, re.IGNORECASE)
    matches = []
    files = [target] if target.is_file() else [p for p in target.rglob("*") if p.is_file()]
    for f in files:
        if any(part.startswith(".") or part == "__pycache__" for part in f.parts):
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for idx, line in enumerate(content.splitlines(), 1):
            if pattern.search(line):
                rel = f.relative_to(WORKSPACE_DIR)
                matches.append(f"{rel}:{idx}: {line[:200]}")
                if len(matches) >= 50:
                    return "\n".join(matches) + "\n... (truncated at 50 matches)"
    return "\n".join(matches) if matches else "No matches found."


def run_command(command: str, timeout: int = 30) -> str:
    bounded_timeout = max(1, min(int(timeout), 120))
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(WORKSPACE_DIR),
            capture_output=True,
            text=True,
            timeout=bounded_timeout,
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        result = f"Exit code: {proc.returncode}"
        if out:
            result += f"\n--- STDOUT ---\n{out[:8000]}"
        if err:
            result += f"\n--- STDERR ---\n{err[:4000]}"
        return result
    except subprocess.TimeoutExpired:
        return f"Command timed out after {bounded_timeout}s."
    except Exception as exc:
        return f"Command execution error: {exc}"


def fetch_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return "Error: URL must start with http:// or https://"
    try:
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": "GlimmerAgent/1.0"})
            resp.raise_for_status()
            text = resp.text
            return text[:10000] + ("\n... (truncated)" if len(text) > 10000 else "")
    except Exception as exc:
        return f"Fetch error: {exc}"


def execute_tool(name: str, arguments: dict[str, Any]) -> str:
    try:
        if name == "list_files":
            return list_files(arguments.get("path", "."))
        if name == "read_file":
            return read_file(
                arguments["path"],
                arguments.get("start_line", 1),
                arguments.get("end_line", 300),
            )
        if name == "write_file":
            return write_file(arguments["path"], arguments["content"])
        if name == "edit_file":
            return edit_file(arguments["path"], arguments["old_text"], arguments["new_text"])
        if name == "search_files":
            return search_files(arguments["query"], arguments.get("path", "."))
        if name == "run_command":
            return run_command(arguments["command"], arguments.get("timeout", 30))
        if name == "fetch_url":
            return fetch_url(arguments["url"])
        return f"Unknown tool: {name}"
    except Exception as exc:
        return f"Tool '{name}' failed: {exc}"
