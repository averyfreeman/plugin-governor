#!/usr/bin/env python3
"""Generate Starlight Markdown API reference docs from ``governor.py`` via ``ast``.

Zero-dependency Python 3.11+ generator that inspects all public classes and
functions in ``governor.py`` and writes formatted Markdown to
``site/src/content/docs/reference/api.md``.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_PATH = REPO_ROOT / "governor.py"
OUTPUT_PATH = REPO_ROOT / "site" / "src" / "content" / "docs" / "reference" / "api.md"

SECTION_ORDER: list[tuple[str, set[str]]] = [
    (
        "Errors & Configuration",
        {
            "GovernorError",
            "expand_path",
            "require_inside",
            "relative_path",
            "resolve_plugins_root",
            "load_config",
        },
    ),
    (
        "Process & Git Primitives",
        {
            "command_text",
            "command_environment",
            "run_command",
            "git_output",
            "parse_default_branch",
            "default_branch",
        },
    ),
    (
        "Semver & Submodule Policy",
        {
            "parse_submodule_status",
            "compute_submodule_drift",
            "submodule_expectation",
            "resolve_remote_ref",
            "parse_semver_tag",
            "remote_tag_entries",
            "remote_tags",
            "latest_remote_tag",
            "local_tag_refs",
            "commit_messages_since",
            "commit_bump_level",
            "next_semver_tag",
            "latest_local_tag",
            "check_submodule_updates",
            "refresh_latest_tag_submodules",
            "update_submodules",
        },
    ),
    (
        "Repository Sync & State",
        {
            "ensure_git_excludes",
            "remove_path",
            "remove_generated_paths",
            "assert_clean_repo",
            "repo_directory",
            "package_directory",
            "sync_state",
            "publish_local_changes",
            "clone_or_update_plugin",
        },
    ),
    (
        "Harness Linking & Cleanup",
        {
            "ensure_symlink",
            "link_harnesses",
            "cleanup_hermes_config",
            "cleanup_pi_metadata",
            "cleanup_antigravity_metadata",
            "cleanup_codex_metadata",
            "cleanup_harnesses",
        },
    ),
    (
        "Manifest, Build & Harness Installation",
        {
            "manifest_file",
            "read_plugin_manifest",
            "verify_plugin_structure",
            "run_manifest_commands",
            "prepare_plugin",
            "expand_plugin_vars",
            "parse_hermes_enabled",
            "is_pi_package_installed",
            "is_pi_mcp_installed",
            "codex_catalog_document",
            "write_codex_catalog",
            "is_codex_plugin_installed",
            "install_harnesses",
        },
    ),
    (
        "CLI & Verification Entrypoints",
        {
            "print_status",
            "verify_all",
            "make_parser",
            "main",
        },
    ),
]


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str:
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(base) for base in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    args_str = ast.unparse(node.args)
    ret_str = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{prefix} {node.name}({args_str}){ret_str}"


def _format_google_docstring(raw_doc: str) -> str:
    """Convert a Google-style docstring into clean Starlight Markdown."""
    cleaned = inspect.cleandoc(raw_doc)
    # Replace reStructuredText double-backticks with standard Markdown single-backticks.
    cleaned = cleaned.replace("``", "`")
    lines = cleaned.splitlines()
    out: list[str] = []
    in_section: str | None = None

    for line in lines:
        stripped = line.strip()
        if stripped in {"Args:", "Returns:", "Raises:", "Notes:", "Attributes:"}:
            in_section = stripped[:-1]
            if out and out[-1] != "":
                out.append("")
            out.append(f"**{in_section}**")
            out.append("")
            continue
        if in_section in {"Args", "Raises", "Attributes"} and line.startswith("    "):
            content = stripped
            if ":" in content and not line.startswith("        "):
                head, tail = content.split(":", 1)
                out.append(f"- `{head.strip()}`: {tail.strip()}")
            elif out:
                out[-1] = f"{out[-1]} {content}"
            else:
                out.append(content)
            continue
        if in_section in {"Returns", "Notes"} and line.startswith("    "):
            content = stripped
            if out and out[-1] != "" and not out[-1].startswith("**"):
                out[-1] = f"{out[-1]} {content}"
            else:
                out.append(content)
            continue
        in_section = None
        out.append(line)

    return "\n".join(out).strip()


def generate_api_markdown(source_path: Path = SOURCE_PATH) -> str:
    """Parse ``source_path`` and render the public API reference Markdown."""
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(source_path))
    module_doc = (ast.get_docstring(tree) or "").strip()

    public_nodes: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef] = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and not node.name.startswith("_")
    ]

    assigned: set[str] = set()
    grouped: list[tuple[str, list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]]] = []
    for title, names in SECTION_ORDER:
        section_nodes = [node for node in public_nodes if node.name in names]
        if section_nodes:
            grouped.append((title, section_nodes))
            assigned.update(node.name for node in section_nodes)

    remaining = [node for node in public_nodes if node.name not in assigned]
    if remaining:
        grouped.append(("Additional Symbols", remaining))

    lines: list[str] = [
        "---",
        "title: Python API Reference",
        "description: Auto-generated reference for all public classes and functions in governor.py.",
        "---",
        "",
        "<!-- Generated by scripts/gen_api_docs.py from governor.py. Do not edit by hand. -->",
        "",
        f"{module_doc}" if module_doc else "Public API of `governor.py`.",
        "",
        f"This page documents all **{len(public_nodes)}** public classes and functions exported by `governor.py` (Python 3.11+ standard library only).",
        "",
    ]

    for section_title, nodes in grouped:
        lines.append(f"## {section_title}")
        lines.append("")
        for node in nodes:
            sig = _format_signature(node)
            doc = ast.get_docstring(node) or "No description provided."
            lines.append(f"### `{node.name}`")
            lines.append("")
            lines.append("```python")
            lines.append(sig)
            lines.append("```")
            lines.append("")
            lines.append(_format_google_docstring(doc))
            lines.append("")
            lines.append(f"*Defined in `governor.py` (line {node.lineno}).*")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Write the generated API reference Markdown to ``OUTPUT_PATH``."""
    markdown = generate_api_markdown(SOURCE_PATH)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(markdown, encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH.relative_to(REPO_ROOT)} ({len(markdown.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
