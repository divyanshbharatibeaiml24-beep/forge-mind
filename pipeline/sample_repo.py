from __future__ import annotations

import shutil
from pathlib import Path
from git import Repo


def create_sample_python_cli_repo(dest_dir: Path) -> Path:
    """Create a real, clean multi-module Python CLI toolkit Git repository for immediate local verification."""
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)

    (dest_dir / "src" / "taskkit").mkdir(parents=True, exist_ok=True)
    (dest_dir / "tests").mkdir(parents=True, exist_ok=True)

    (dest_dir / "pyproject.toml").write_text(
        """[build-system]
requires = ["setuptools>=61.0"]
build-backend = "setuptools.build_meta"

[project]
name = "taskkit"
version = "0.4.2"
description = "Lightweight modular CLI command and parameter execution toolkit"
requires-python = ">=3.10"
dependencies = []

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
""",
        encoding="utf-8",
    )

    (dest_dir / "README.md").write_text(
        """# TaskKit

A lightweight, zero-dependency Python toolkit for building modular CLI commands, parameter resolvers, and output formatters.

## Features
- Command registration via `CommandRegistry`
- Invocation `Context` with default parameter maps
- Built-in text output formatting helpers
""",
        encoding="utf-8",
    )

    (dest_dir / "src" / "taskkit" / "__init__.py").write_text(
        '''"""TaskKit: modular Python command execution toolkit."""

from .context import CommandContext
from .registry import Command, CommandRegistry
from .formatter import format_line, render_table
from .validator import validate_identifier, coerce_int

__all__ = [
    "Command",
    "CommandContext",
    "CommandRegistry",
    "format_line",
    "render_table",
    "validate_identifier",
    "coerce_int",
]
''',
        encoding="utf-8",
    )

    (dest_dir / "src" / "taskkit" / "context.py").write_text(
        '''"""Execution context and default parameter map management."""
from __future__ import annotations

from typing import Any, Dict, Optional


class CommandContext:
    """Holds runtime parameters, environment defaults, and parent context linkage."""

    def __init__(
        self,
        command_name: str,
        params: Optional[Dict[str, Any]] = None,
        default_map: Optional[Dict[str, Any]] = None,
        parent: Optional["CommandContext"] = None,
    ) -> None:
        self.command_name = command_name
        self.params: Dict[str, Any] = dict(params or {})
        self.default_map: Dict[str, Any] = dict(default_map or {})
        self.parent = parent

    def get_param(self, key: str, fallback: Any = None) -> Any:
        """Resolve a parameter from explicit params, then default_map, then parent context."""
        if key in self.params and self.params[key] is not None:
            return self.params[key]
        if key in self.default_map:
            return self.default_map[key]
        if self.parent is not None:
            return self.parent.get_param(key, fallback)
        return fallback
''',
        encoding="utf-8",
    )

    (dest_dir / "src" / "taskkit" / "registry.py").write_text(
        '''"""Command registration and invocation dispatch."""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional
from .context import CommandContext


class Command:
    """Represents an executable CLI command."""

    def __init__(self, name: str, callback: Callable[..., Any], help_text: str = "") -> None:
        self.name = name
        self.callback = callback
        self.help_text = help_text

    def invoke(self, ctx: CommandContext) -> Any:
        """Invoke the command callback with the supplied CommandContext."""
        return self.callback(ctx)


class CommandRegistry:
    """Registry mapping command names to Command objects."""

    def __init__(self) -> None:
        self._commands: Dict[str, Command] = {}

    def register_command(self, name: str, callback: Callable[..., Any], help_text: str = "") -> Command:
        """Register a named command handler."""
        if not name or not name.strip():
            raise ValueError("Command name must not be empty.")
        cmd = Command(name=name.strip(), callback=callback, help_text=help_text)
        self._commands[cmd.name] = cmd
        return cmd

    def get_command(self, name: str) -> Optional[Command]:
        return self._commands.get(name)

    def list_commands(self) -> List[str]:
        return sorted(self._commands.keys())

    def dispatch(self, name: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Look up and execute a registered command."""
        cmd = self.get_command(name)
        if cmd is None:
            raise KeyError(f"Unknown command: {name}")
        ctx = CommandContext(command_name=name, params=params)
        return cmd.invoke(ctx)
''',
        encoding="utf-8",
    )

    (dest_dir / "src" / "taskkit" / "formatter.py").write_text(
        '''"""Plain-text formatting utilities for CLI output."""
from __future__ import annotations

from typing import Iterable, Sequence


def format_line(label: str, value: object) -> str:
    """Format a key-value pair as a clean aligned text line."""
    return f"{label}: {value}"


def render_table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Render an ASCII table from headers and row sequences."""
    str_rows = [[str(c) for c in r] for r in rows]
    widths = [len(h) for h in headers]
    for row in str_rows:
        for idx, cell in enumerate(row):
            if idx < len(widths):
                widths[idx] = max(widths[idx], len(cell))
    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep_line = "-+-".join("-" * w for w in widths)
    body_lines = [
        " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row))
        for row in str_rows
    ]
    return "\\n".join([header_line, sep_line, *body_lines])
''',
        encoding="utf-8",
    )

    (dest_dir / "src" / "taskkit" / "validator.py").write_text(
        '''"""Input validation and coercion helpers."""
from __future__ import annotations

import re


def validate_identifier(name: str) -> str:
    """Validate that an identifier uses lowercase alphanumeric characters or underscores."""
    if not isinstance(name, str) or not re.match(r"^[a-z][a-z0-9_]{1,48}$", name):
        raise ValueError(f"Invalid identifier: {name!r}")
    return name


def coerce_int(raw: object, minimum: int | None = None, maximum: int | None = None) -> int:
    """Parse an integer and enforce optional inclusive bounds."""
    val = int(raw)  # type: ignore[arg-type]
    if minimum is not None and val < minimum:
        raise ValueError(f"Value {val} is below minimum {minimum}")
    if maximum is not None and val > maximum:
        raise ValueError(f"Value {val} exceeds maximum {maximum}")
    return val
''',
        encoding="utf-8",
    )

    (dest_dir / "tests" / "test_context_and_registry.py").write_text(
        '''import pytest
from taskkit import CommandContext, CommandRegistry


def test_context_param_resolution():
    parent = CommandContext("root", default_map={"env": "dev", "retries": 2})
    child = CommandContext("sub", params={"env": "prod"}, parent=parent)
    assert child.get_param("env") == "prod"
    assert child.get_param("retries") == 2
    assert child.get_param("missing", "fallback") == "fallback"


def test_registry_dispatch_and_unknown_error():
    reg = CommandRegistry()
    reg.register_command("greet", lambda ctx: f"hi {ctx.get_param('user', 'world')}")
    assert reg.list_commands() == ["greet"]
    assert reg.dispatch("greet", {"user": "forge"}) == "hi forge"
    with pytest.raises(KeyError):
        reg.dispatch("missing")
''',
        encoding="utf-8",
    )

    (dest_dir / "tests" / "test_formatter_and_validator.py").write_text(
        '''import pytest
from taskkit import coerce_int, format_line, render_table, validate_identifier


def test_format_line_and_table():
    assert format_line("status", "ok") == "status: ok"
    tbl = render_table(["k", "v"], [["a", 1], ["bb", 22]])
    assert "k  | v" in tbl
    assert "bb | 22" in tbl


def test_validators():
    assert validate_identifier("task_one") == "task_one"
    with pytest.raises(ValueError):
        validate_identifier("Invalid-Name")
    assert coerce_int("10", minimum=1, maximum=20) == 10
    with pytest.raises(ValueError):
        coerce_int("99", maximum=20)
''',
        encoding="utf-8",
    )

    repo = Repo.init(dest_dir)
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "FORGE-MIND Builder")
        cw.set_value("user", "email", "builder@forge-mind.local")
    repo.index.add("*")
    repo.index.commit("chore: initialize TaskKit core modules and pytest suite")
    return dest_dir
