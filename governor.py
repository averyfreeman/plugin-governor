#!/usr/bin/env python3
"""Governor: centralized multi-harness plugin & submodule manager."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any


GOVERNOR_ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = GOVERNOR_ROOT / "governor.toml"


class GovernorError(RuntimeError):
    """Raised when Governor encounters an invalid configuration or failed operation."""


def expand_path(value: str | Path) -> Path:
    text = str(value).replace("$HOME", str(Path.home()))
    text = os.path.expandvars(text)
    return Path(text).expanduser().resolve()


def require_inside(root: Path, candidate: Path, label: str) -> Path:
    root = root.resolve()
    resolved = candidate.expanduser().resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise GovernorError(f"{label} must remain inside {root}: {candidate}") from exc
    return resolved


def relative_path(base: Path, value: str, label: str, root: Path) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = base / candidate
    return require_inside(root, candidate, label)


def resolve_plugins_root(config: dict[str, Any]) -> Path:
    raw = config.get("plugins_root", "$HOME/.agents/plugins")
    return expand_path(raw)


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    path = Path(path).expanduser()
    if not path.is_file():
        raise GovernorError(
            f"Config file not found: {path}. Copy governor.example.toml to governor.toml and customize it."
        )
    try:
        raw = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            config = json.loads(raw)
        else:
            config = tomllib.loads(raw)
    except (OSError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        raise GovernorError(f"Cannot read Governor config {path}: {exc}") from exc

    if config.get("schema_version") != 2:
        raise GovernorError("Unsupported Governor config schema_version (expected 2)")

    plugins = config.get("plugins", [])
    ids = [item.get("id") for item in plugins]
    if not ids or any(not item for item in ids) or len(ids) != len(set(ids)):
        raise GovernorError("Plugin ids must be present and unique")

    allowed_prefixes = config.get("allowed_git_prefixes", [])
    legacy_owners: dict[str, str] = {}
    for plugin in plugins:
        repository = plugin.get("repository", "")
        if not repository:
            raise GovernorError(f"Plugin {plugin['id']} is missing repository URL")
        if allowed_prefixes and not any(repository.startswith(prefix) for prefix in allowed_prefixes):
            raise GovernorError(
                f"Plugin {plugin['id']} repository is outside allowed_git_prefixes: {repository}"
            )
        if any(key in plugin for key in ("ref", "branch", "commit", "tag", "sha")):
            raise GovernorError(f"Plugin {plugin['id']} must follow the repository default branch")
        legacy_ids = plugin.get("legacy_ids", [])
        if not isinstance(legacy_ids, list) or any(
            not isinstance(item, str) or not item.strip() for item in legacy_ids
        ):
            raise GovernorError(f"Plugin {plugin['id']} legacy_ids must be a list of non-empty strings")
        for legacy in legacy_ids:
            if legacy in ids:
                raise GovernorError(
                    f"Plugin {plugin['id']} legacy id collides with active plugin id: {legacy}"
                )
            owner = legacy_owners.get(legacy)
            if owner and owner != plugin["id"]:
                raise GovernorError(
                    f"Legacy id {legacy} is shared by plugins {owner} and {plugin['id']}"
                )
            legacy_owners[legacy] = plugin["id"]

    for harness_name, hcfg in config.get("harnesses", {}).items():
        obsolete = hcfg.get("obsolete_marketplaces", [])
        if not isinstance(obsolete, list) or any(
            not isinstance(item, str) or not item.strip() for item in obsolete
        ):
            raise GovernorError(
                f"Harness {harness_name} obsolete_marketplaces must be a list of non-empty strings"
            )

    return config


def command_text(argv: list[str]) -> str:
    return shlex.join([str(item) for item in argv])


def command_environment(argv: list[str]) -> dict[str, str]:
    environment = os.environ.copy()
    executable = Path(argv[0]).name if argv else ""
    if executable == "uv" or executable.startswith("python"):
        environment.pop("VIRTUAL_ENV", None)
        environment.pop("PYTHONPATH", None)
        environment.pop("PYTHONHOME", None)
        environment["PYTHONNOUSERSITE"] = "1"
    return environment


def run_command(
    argv: list[str],
    cwd: Path,
    *,
    check: bool = True,
    capture: bool = False,
    timeout: int | None = None,
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    print(f"$ (cd {cwd} && {command_text(argv)})", file=sys.stderr)
    try:
        environment = command_environment(argv)
        if env_extra:
            environment.update(env_extra)
        result = subprocess.run(
            argv,
            cwd=cwd,
            env=environment,
            text=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GovernorError(f"Command failed to start or timed out: {command_text(argv)}: {exc}") from exc
    if check and result.returncode != 0:
        output = ""
        if capture:
            output = f"\n{result.stdout or ''}{result.stderr or ''}"
        raise GovernorError(f"Command exited {result.returncode}: {command_text(argv)}{output}")
    return result


def git_output(repo: Path, *args: str, check: bool = True) -> str:
    result = run_command(["git", *args], repo, check=check, capture=True)
    return result.stdout or ""


def parse_default_branch(output: str) -> str:
    match = re.search(r"^ref:\s+refs/heads/([^\s]+)\s+HEAD$", output, re.MULTILINE)
    if not match:
        raise GovernorError("Cannot determine the repository default branch")
    return match.group(1)


def default_branch(repo: Path) -> str:
    return parse_default_branch(git_output(repo, "ls-remote", "--symref", "origin", "HEAD"))


def parse_submodule_status(output: str) -> list[str]:
    return [line for line in output.splitlines() if line and line[0] in "-+U"]


def compute_submodule_drift(entries: list[dict[str, str]]) -> list[dict[str, str]]:
    return [item for item in entries if item.get("recorded") != item.get("remote")]


def submodule_expectation(plugin: dict[str, Any], sub_path: str) -> str | None:
    policy = plugin.get("submodule_policy", {}).get(sub_path)
    if policy == "skip":
        return None
    return policy or "HEAD"


def resolve_remote_ref(repo: Path, ref: str) -> str:
    if re.fullmatch(r"[0-9a-fA-F]{40}", ref):
        return ref.lower()
    if ref == "HEAD":
        candidates = ["HEAD"]
    else:
        candidates = [
            f"refs/tags/{ref}^{{}}",
            f"refs/tags/{ref}",
            f"refs/heads/{ref}",
            ref,
        ]
    for candidate in candidates:
        output = git_output(repo, "ls-remote", "origin", candidate, check=False).strip()
        if output:
            return output.split()[0]
    raise GovernorError(f"Cannot resolve remote ref {ref} for {repo}")


SEMVER_TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def parse_semver_tag(tag: str) -> tuple[int, int, int] | None:
    match = SEMVER_TAG_RE.match(tag.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def remote_tag_entries(repo: Path) -> dict[str, dict[str, str]]:
    output = git_output(repo, "ls-remote", "--tags", "origin", check=False)
    entries: dict[str, dict[str, str]] = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        sha, ref = parts[0], parts[1]
        if not ref.startswith("refs/tags/"):
            continue
        name = ref.removeprefix("refs/tags/")
        peeled = name.endswith("^{}")
        if peeled:
            name = name[:-3]
        entry = entries.setdefault(name, {})
        if peeled:
            entry["peeled"] = sha
        else:
            entry["ref"] = sha
    return entries


def remote_tags(repo: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for name, entry in remote_tag_entries(repo).items():
        sha = entry.get("ref") or entry.get("peeled")
        if sha:
            result[name] = sha
    return result


def latest_remote_tag(repo: Path) -> tuple[str, str] | None:
    candidates: list[tuple[tuple[int, int, int], str, str]] = []
    for name, entry in remote_tag_entries(repo).items():
        parsed = parse_semver_tag(name)
        sha = entry.get("peeled") or entry.get("ref")
        if parsed is None or not sha:
            continue
        candidates.append((parsed, name, sha))
    if not candidates:
        return None
    _, name, sha = max(candidates, key=lambda item: item[0])
    return name, sha


def local_tag_refs(repo: Path) -> dict[str, str]:
    names = [
        line.strip()
        for line in git_output(repo, "for-each-ref", "--format=%(refname:short)", "refs/tags").splitlines()
        if line.strip()
    ]
    return {name: git_output(repo, "rev-parse", name).strip() for name in names}


def commit_messages_since(repo: Path, latest_tag: str | None) -> list[str]:
    revision_range = f"{latest_tag}..HEAD" if latest_tag else "HEAD"
    output = git_output(repo, "log", "--format=%B%x00", revision_range, check=False)
    return [chunk.strip() for chunk in output.split("\x00") if chunk.strip()]


def commit_bump_level(messages: list[str]) -> str:
    level = "patch"
    for message in messages:
        lines = message.splitlines()
        subject = lines[0] if lines else ""
        breaking = bool(re.match(r"^[\w-]+(?:\([^)]*\))?!:", subject)) or any(
            line.strip().startswith(("BREAKING CHANGE", "BREAKING-CHANGE")) for line in lines
        )
        if breaking:
            return "major"
        if re.match(r"^feat(?:\([^)]*\))?!?:", subject):
            level = "minor"
    return level


def next_semver_tag(latest_tag: str | None, messages: list[str]) -> str:
    if latest_tag is None:
        return "v0.1.0"
    parsed = parse_semver_tag(latest_tag)
    if parsed is None:
        raise GovernorError(f"Cannot parse latest tag as semver: {latest_tag}")
    major, minor, patch = parsed
    level = commit_bump_level(messages)
    if level == "major":
        if major == 0:
            return f"v0.{minor + 1}.0"
        return f"v{major + 1}.0.0"
    if level == "minor":
        return f"v{major}.{minor + 1}.0"
    return f"v{major}.{minor}.{patch + 1}"


def latest_local_tag(repo: Path) -> str | None:
    candidates = [
        (parsed, name)
        for name in local_tag_refs(repo)
        if (parsed := parse_semver_tag(name)) is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


def check_submodule_updates(
    repo: Path, plugin: dict[str, Any] | None = None
) -> list[dict[str, str]]:
    if not (repo / ".gitmodules").is_file():
        return []
    status_out = git_output(repo, "submodule", "status")
    entries: list[dict[str, str]] = []
    plugin = plugin or {}
    for line in status_out.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.lstrip("-+U").strip().split()
        if len(parts) < 2:
            continue
        recorded, sub_path = parts[0], parts[1]
        expectation = submodule_expectation(plugin, sub_path)
        if expectation is None:
            continue
        sub_dir = repo / sub_path
        if not sub_dir.is_dir():
            entries.append({"path": sub_path, "recorded": recorded, "remote": "uninitialized"})
            continue
        try:
            if expectation == "latest-tag":
                latest = latest_remote_tag(sub_dir)
                remote_commit = latest[1] if latest else "unknown"
            else:
                remote_commit = resolve_remote_ref(sub_dir, expectation)
        except (GovernorError, IndexError):
            remote_commit = "unknown"
        entries.append({"path": sub_path, "recorded": recorded, "remote": remote_commit})
    return compute_submodule_drift(entries)


def refresh_latest_tag_submodules(
    repo: Path, plugin: dict[str, Any], paths: list[str] | None = None
) -> list[dict[str, str]]:
    if not (repo / ".gitmodules").is_file():
        return []
    if paths is None:
        paths = []
        for line in git_output(repo, "submodule", "status").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            parts = stripped.lstrip("-+U").strip().split()
            if len(parts) >= 2 and submodule_expectation(plugin, parts[1]) == "latest-tag":
                paths.append(parts[1])
    updated: list[dict[str, str]] = []
    pin_file_name = plugin.get("submodule_pin_file")
    pin_path: Path | None = None
    pin_data: dict[str, Any] | None = None
    if pin_file_name:
        pin_path = relative_path(repo, pin_file_name, "Submodule pin file", repo)
        if pin_path.is_file():
            try:
                loaded = json.loads(pin_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise GovernorError(f"Invalid submodule pin file {pin_path}: {exc}") from exc
            if isinstance(loaded, dict):
                pin_data = loaded
    for sub_path in paths:
        sub_dir = repo / sub_path
        if not sub_dir.is_dir():
            continue
        latest = latest_remote_tag(sub_dir)
        if not latest:
            continue
        tag, commit = latest
        current = git_output(sub_dir, "rev-parse", "HEAD", check=False).strip()
        if current == commit:
            continue
        sub_status = git_output(sub_dir, "status", "--porcelain=v1", "--untracked-files=no", check=False)
        if sub_status.strip():
            raise GovernorError(f"Refusing to update modified submodule {sub_dir}:\n{sub_status}")
        run_command(["git", "fetch", "--tags", "origin"], sub_dir)
        run_command(["git", "checkout", "--detach", commit], sub_dir)
        updated.append({"path": sub_path, "ref": tag, "commit": commit})
        if pin_data is not None:
            key = Path(sub_path).name
            if isinstance(pin_data.get(key), dict):
                pin_data[key]["ref"] = tag
                pin_data[key]["commit"] = commit
            else:
                pin_data[key] = {"ref": tag, "commit": commit}
    if updated and pin_path is not None and pin_data is not None:
        pin_path.write_text(json.dumps(pin_data, indent=2) + "\n", encoding="utf-8")
    return updated


def update_submodules(repo: Path, plugin: dict[str, Any]) -> None:
    if not (repo / ".gitmodules").is_file():
        return
    paths: list[str] = []
    latest_paths: list[str] = []
    for line in git_output(repo, "submodule", "status").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.lstrip("-+U").strip().split()
        if len(parts) < 2:
            continue
        expectation = submodule_expectation(plugin, parts[1])
        if expectation == "HEAD":
            paths.append(parts[1])
        elif expectation == "latest-tag":
            latest_paths.append(parts[1])
    run_command(["git", "submodule", "sync", "--recursive"], repo)
    if paths:
        run_command(
            ["git", "submodule", "update", "--init", "--recursive", "--remote", "--merge", *paths],
            repo,
        )
    if latest_paths:
        refresh_latest_tag_submodules(repo, plugin, latest_paths)


def ensure_git_excludes(repo: Path, paths: list[str]) -> None:
    git_dir_value = git_output(repo, "rev-parse", "--git-dir").strip()
    git_dir = Path(git_dir_value)
    if not git_dir.is_absolute():
        git_dir = (repo / git_dir).resolve()
    exclude = git_dir / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    lines = set(existing.splitlines())
    additions = []
    for value in paths:
        normalized = "/" + Path(value).as_posix().strip("/")
        if normalized not in lines:
            additions.append(normalized)
    if additions:
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        exclude.write_text(existing + prefix + "\n".join(additions) + "\n", encoding="utf-8")


def remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def remove_generated_paths(repo: Path, paths: list[str], plugins_root: Path) -> None:
    for value in paths:
        target = relative_path(repo, value, "Generated plugin artifact", plugins_root)
        if not target.exists() and not target.is_symlink():
            continue
        remove_path(target)


def assert_clean_repo(repo: Path) -> None:
    status = git_output(repo, "status", "--porcelain=v1", "--untracked-files=all")
    if status.strip():
        raise GovernorError(f"Refusing to update a modified plugin checkout at {repo}:\n{status}")


def repo_directory(plugin: dict[str, Any], plugins_root: Path) -> Path:
    return relative_path(plugins_root, plugin["directory"], "Plugin checkout", plugins_root)


def package_directory(plugin: dict[str, Any], plugins_root: Path) -> Path:
    repo = repo_directory(plugin, plugins_root)
    return relative_path(repo, plugin.get("package_path", "."), "Plugin package", plugins_root)


def sync_state(repo: Path, branch: str) -> dict[str, Any]:
    counts = git_output(
        repo, "rev-list", "--left-right", "--count", f"HEAD...origin/{branch}", check=False
    ).split()
    ahead = int(counts[0]) if len(counts) >= 2 else 0
    behind = int(counts[1]) if len(counts) >= 2 else 0
    status = git_output(repo, "status", "--porcelain=v1", "--untracked-files=all")
    dirty = [line for line in status.splitlines() if line.strip()]
    remote = remote_tags(repo)
    local = local_tag_refs(repo)
    unpushed_tags = [tag for tag, sha in local.items() if remote.get(tag) != sha]
    return {
        "ahead": ahead,
        "behind": behind,
        "dirty": dirty,
        "unpushed_tags": unpushed_tags,
        "local_work": bool(dirty) or ahead > 0 or bool(unpushed_tags),
        "diverged": ahead > 0 and behind > 0,
    }


def publish_local_changes(
    plugin: dict[str, Any],
    repo: Path,
    report: dict[str, Any],
    state: dict[str, Any],
    *,
    auto_confirm: bool,
    no_push: bool,
    interactive: bool | None,
) -> dict[str, Any]:
    dirty = state["dirty"]
    ahead = state["ahead"]
    unpushed_tags = state["unpushed_tags"]
    head_tags = [
        tag.strip()
        for tag in git_output(repo, "tag", "--points-at", "HEAD", check=False).splitlines()
        if tag.strip() and parse_semver_tag(tag.strip()) is not None
    ]
    if dirty:
        latest_tag = latest_local_tag(repo)
        preview = commit_messages_since(repo, latest_tag)
        preview.append("chore: sync local changes")
        candidate_tag = next_semver_tag(latest_tag, preview)
    elif head_tags:
        candidate_tag = max(head_tags, key=lambda tag: parse_semver_tag(tag) or (0, 0, 0))
    else:
        latest_tag = latest_local_tag(repo)
        candidate_tag = next_semver_tag(latest_tag, commit_messages_since(repo, latest_tag))
    parts: list[str] = []
    if dirty:
        parts.append(f"{len(dirty)} changed file(s)")
    if ahead:
        parts.append(f"{ahead} unpushed commit(s)")
    if unpushed_tags:
        parts.append(f"{len(unpushed_tags)} unpushed tag(s)")
    question = f"{plugin['id']}: {', '.join(parts)} -> commit, tag {candidate_tag}, push? [y/N] "
    report["tag"] = candidate_tag
    if no_push:
        report["action"] = "pending"
        return report
    approved = auto_confirm
    if not approved:
        is_tty = interactive if interactive is not None else (sys.stdin.isatty() and sys.stdout.isatty())
        if not is_tty:
            report["action"] = "pending"
            return report
        try:
            answer = input(question).strip().lower()
        except EOFError:
            answer = ""
        approved = answer in ("y", "yes")
    if not approved:
        report["action"] = "skipped"
        return report
    if dirty:
        run_command(["git", "add", "-A"], repo)
        run_command(["git", "commit", "-m", "chore: sync local changes"], repo)
    new_head_tags = [
        tag.strip()
        for tag in git_output(repo, "tag", "--points-at", "HEAD", check=False).splitlines()
        if tag.strip() and parse_semver_tag(tag.strip()) is not None
    ]
    if new_head_tags:
        new_tag = max(new_head_tags, key=lambda tag: parse_semver_tag(tag) or (0, 0, 0))
    else:
        latest_tag = latest_local_tag(repo)
        new_tag = next_semver_tag(latest_tag, commit_messages_since(repo, latest_tag))
        run_command(["git", "tag", "-a", new_tag, "-m", f"Release {new_tag}"], repo)
    branch = git_output(repo, "branch", "--show-current").strip()
    run_command(["git", "push", "origin", branch], repo)
    remote = remote_tags(repo)
    for tag, sha in local_tag_refs(repo).items():
        if remote.get(tag) != sha:
            run_command(["git", "push", "origin", f"refs/tags/{tag}"], repo)
    report["action"] = "published"
    report["tag"] = new_tag
    return report


def clone_or_update_plugin(
    plugin: dict[str, Any],
    plugins_root: Path,
    *,
    do_update_submodules: bool = False,
    auto_confirm: bool = False,
    no_push: bool = False,
    interactive: bool | None = None,
) -> dict[str, Any]:
    plugins_root.mkdir(parents=True, exist_ok=True)
    repo = repo_directory(plugin, plugins_root)
    if repo.is_symlink():
        raise GovernorError(f"Plugin checkout must be a clone, not a symlink: {repo}")
    if not repo.exists():
        run_command(["git", "clone", "--recurse-submodules", plugin["repository"], str(repo)], plugins_root)
    if not (repo / ".git").exists():
        raise GovernorError(f"Plugin checkout is missing Git metadata: {repo}")

    actual_remote = git_output(repo, "remote", "get-url", "origin").strip()
    normalize = lambda url: url.removesuffix(".git").rstrip("/").lower()
    if normalize(actual_remote) != normalize(plugin["repository"]):
        raise GovernorError(f"Unexpected origin for {repo}: {actual_remote} (expected {plugin['repository']})")

    generated = plugin.get("generated_paths", [])
    ensure_git_excludes(repo, generated)
    remove_generated_paths(repo, generated, plugins_root)

    branch = default_branch(repo)
    run_command(["git", "fetch", "--prune", "origin"], repo)
    remote_ref = f"origin/{branch}"
    local_branch = git_output(repo, "branch", "--show-current").strip()
    if local_branch != branch:
        existing = git_output(repo, "branch", "--list", branch).strip()
        if existing:
            run_command(["git", "switch", branch], repo)
        else:
            run_command(["git", "switch", "--track", "-c", branch, remote_ref], repo)

    report: dict[str, Any] = {"id": plugin["id"], "repo": str(repo), "status": "unknown", "action": "none"}
    state = sync_state(repo, branch)
    if state["diverged"]:
        report.update(status="diverged", action="skipped", ahead=state["ahead"], behind=state["behind"])
        print(
            f"DIVERGED {plugin['id']}: {state['ahead']} local commit(s), {state['behind']} remote commit(s); skipped",
            file=sys.stderr,
        )
        return report

    if (repo / ".gitmodules").is_file():
        run_command(["git", "submodule", "sync", "--recursive"], repo)
        run_command(["git", "submodule", "update", "--init", "--recursive"], repo)
        if do_update_submodules:
            update_submodules(repo, plugin)
        else:
            refresh_latest_tag_submodules(repo, plugin)

    state = sync_state(repo, branch)
    if state["diverged"]:
        report.update(status="diverged", action="skipped", ahead=state["ahead"], behind=state["behind"])
        print(
            f"DIVERGED {plugin['id']}: {state['ahead']} local commit(s), {state['behind']} remote commit(s); skipped",
            file=sys.stderr,
        )
        return report
    if state["behind"] > 0 and state["local_work"]:
        report.update(
            status="blocked",
            action="skipped",
            ahead=state["ahead"],
            behind=state["behind"],
            dirty=len(state["dirty"]),
        )
        print(
            f"BLOCKED {plugin['id']}: local changes with {state['behind']} remote commit(s) behind; skipped",
            file=sys.stderr,
        )
        return report
    if state["local_work"]:
        report.update(
            status="local-changes",
            dirty=len(state["dirty"]),
            ahead=state["ahead"],
            unpushed_tags=state["unpushed_tags"],
        )
        return publish_local_changes(
            plugin,
            repo,
            report,
            state,
            auto_confirm=auto_confirm,
            no_push=no_push,
            interactive=interactive,
        )
    if state["behind"] > 0:
        run_command(["git", "merge", "--ff-only", remote_ref], repo)
        report.update(status="fast-forwarded", action="updated", behind=state["behind"])
        return report
    report.update(status="synced")
    return report


def ensure_symlink(link_path: Path, target_path: Path, *, force: bool = False) -> str:
    target = target_path.expanduser().resolve()
    if not target.exists():
        raise GovernorError(f"Cannot create symlink {link_path}: target does not exist ({target})")
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if link_path.is_symlink():
        if link_path.resolve() == target:
            return "ok"
        link_path.unlink()
        link_path.symlink_to(target)
        return "updated"
    if link_path.exists():
        if not force:
            raise GovernorError(
                f"Refusing to replace non-symlink path {link_path} without --force"
            )
        remove_path(link_path)
    link_path.symlink_to(target)
    return "created"


def link_harnesses(config: dict[str, Any], *, force: bool = False) -> dict[str, list[str]]:
    plugins_root = resolve_plugins_root(config)
    harnesses = config.get("harnesses", {})
    report: dict[str, list[str]] = {}

    for harness_name, hcfg in harnesses.items():
        if not hcfg.get("enabled", False):
            continue
        mode = hcfg.get("mode", "")
        actions: list[str] = []

        if mode == "symlink":
            plugins_dir = expand_path(hcfg["plugins_dir"])
            plugins_dir.mkdir(parents=True, exist_ok=True)
            obsolete_links = list(hcfg.get("remove_obsolete_links", []))
            for plugin in config.get("plugins", []):
                obsolete_links.extend(plugin.get("legacy_ids", []))
            for obsolete in dict.fromkeys(obsolete_links):
                old_link = plugins_dir / obsolete
                if old_link.is_symlink():
                    old_link.unlink()
                    actions.append(f"removed obsolete link {obsolete}")
                elif old_link.exists() and force:
                    remove_path(old_link)
                    actions.append(f"removed obsolete path {obsolete}")

            for plugin in config.get("plugins", []):
                if plugin.get("manage_only") or harness_name not in plugin.get("harnesses", []):
                    continue
                pkg = package_directory(plugin, plugins_root)
                state = ensure_symlink(plugins_dir / plugin["id"], pkg, force=force)
                actions.append(f"{plugin['id']}: {state}")
            report[harness_name] = actions

        elif mode == "skill-symlink":
            skills_dir = expand_path(hcfg["skills_dir"])
            skills_dir.mkdir(parents=True, exist_ok=True)
            for plugin in config.get("plugins", []):
                if plugin.get("manage_only") or harness_name not in plugin.get("harnesses", []):
                    continue
                pkg = package_directory(plugin, plugins_root)
                pkg_skills = pkg / "skills"
                if not pkg_skills.is_dir():
                    continue
                for skill_md in sorted(pkg_skills.rglob("SKILL.md")):
                    skill_folder = skill_md.parent
                    link_name = f"{plugin['id']}--{skill_folder.name}"
                    state = ensure_symlink(skills_dir / link_name, skill_folder, force=force)
                    actions.append(f"{link_name}: {state}")
            report[harness_name] = actions

    return report


def _indent_width(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def cleanup_hermes_config(config_file: Path, legacy_ids: set[str]) -> list[str]:
    """Remove obsolete plugin ids from Hermes plugins.enabled/disabled lists."""
    if not legacy_ids or not config_file.is_file():
        return []
    lines = config_file.read_text(encoding="utf-8").splitlines(keepends=True)
    out: list[str] = []
    removed: list[str] = []
    in_plugins = False
    plugins_indent = 0
    list_key: str | None = None
    list_indent = 0
    for line in lines:
        stripped = line.strip()
        indent = _indent_width(line)
        if not in_plugins:
            if re.match(r"^plugins:\s*(?:#.*)?$", line.rstrip("\r\n")):
                in_plugins = True
                plugins_indent = indent
                list_key = None
            out.append(line)
            continue
        if stripped and not stripped.startswith("#") and indent <= plugins_indent:
            in_plugins = False
            list_key = None
            out.append(line)
            continue
        key_match = re.match(r"^(\s+)(enabled|disabled):\s*(?:#.*)?$", line.rstrip("\r\n"))
        if key_match:
            list_key = key_match.group(2)
            list_indent = len(key_match.group(1))
            out.append(line)
            continue
        if list_key and stripped and not stripped.startswith("#") and indent <= list_indent:
            list_key = None
        if list_key:
            item_match = re.match(r"^\s*-\s*(.+?)\s*$", line.rstrip("\r\n"))
            if item_match:
                value = item_match.group(1).strip()
                if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
                    value = value[1:-1]
                else:
                    value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
                if value in legacy_ids:
                    removed.append(f"removed hermes {list_key} entry {value}")
                    continue
        out.append(line)
    if removed:
        config_file.write_text("".join(out), encoding="utf-8")
    return removed


def _resolve_pi_package_source(source: str, agent_dir: Path) -> Path | None:
    if source.startswith(("npm:", "git:", "http://", "https://", "ssh://")):
        return None
    candidate = Path(source).expanduser()
    if not candidate.is_absolute():
        return (agent_dir / candidate).resolve()
    return candidate.resolve()


def _rewrite_pi_filter(
    value: str,
    plugin_id: str,
    legacy_ids: set[str],
    package: Path,
) -> tuple[str, str | None]:
    prefix = value[0] if value[:1] in "+-" else ""
    raw = value[1:] if prefix else value
    parts = raw.split("/")
    replacements: dict[str, str] = {}
    for index, part in enumerate(parts):
        for legacy in sorted(legacy_ids, key=len, reverse=True):
            if part == legacy:
                replacements[part] = plugin_id
                break
            if part.startswith(legacy + "-") or part.startswith(legacy + "."):
                replacements[part] = plugin_id + part[len(legacy):]
                break
    if not replacements:
        return value, None
    new_raw = "/".join(replacements.get(part, part) for part in parts)
    target_rel = new_raw[2:] if new_raw.startswith("./") else new_raw
    if not (package / target_rel).exists():
        return value, None
    new_value = prefix + new_raw
    return new_value, f"{value} -> {new_value}"


def cleanup_pi_metadata(
    config: dict[str, Any], hcfg: dict[str, Any], plugins_root: Path
) -> list[str]:
    """Rewrite legacy plugin path components in Pi per-package filters."""
    agent_dir = expand_path(hcfg.get("agent_dir", "$HOME/.pi/agent"))
    settings_path = agent_dir / "settings.json"
    if not settings_path.is_file():
        return []
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise GovernorError(f"Invalid Pi settings file {settings_path}: {exc}") from exc
    packages = data.get("packages", [])
    if not isinstance(packages, list):
        return []
    actions: list[str] = []
    for plugin in config.get("plugins", []):
        legacy_ids = set(plugin.get("legacy_ids", []))
        if not legacy_ids:
            continue
        package = package_directory(plugin, plugins_root)
        if not package.is_dir():
            continue
        for entry in packages:
            if not isinstance(entry, dict):
                continue
            source = entry.get("source")
            if not isinstance(source, str):
                continue
            if _resolve_pi_package_source(source, agent_dir) != package.resolve():
                continue
            for key in ("skills", "extensions"):
                values = entry.get(key)
                if not isinstance(values, list):
                    continue
                updated: list[Any] = []
                for value in values:
                    if isinstance(value, str):
                        new_value, action = _rewrite_pi_filter(
                            value, plugin["id"], legacy_ids, package
                        )
                        if action:
                            actions.append(f"pi {key}: {action}")
                            updated.append(new_value)
                            continue
                    updated.append(value)
                entry[key] = updated
    if actions:
        settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return actions


def cleanup_antigravity_metadata(
    hcfg: dict[str, Any], legacy_ids: set[str]
) -> list[str]:
    """Remove obsolete plugin entries from Antigravity CLI's config.json."""
    if not legacy_ids:
        return []
    config_path = (
        expand_path(hcfg["config_file"])
        if hcfg.get("config_file")
        else expand_path(hcfg["plugins_dir"]).parent / "config.json"
    )
    if not config_path.is_file():
        return []
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise GovernorError(f"Invalid Antigravity config {config_path}: {exc}") from exc
    plugins = data.get("plugins")
    if not isinstance(plugins, dict):
        return []
    actions: list[str] = []
    for legacy in sorted(legacy_ids):
        if legacy in plugins:
            del plugins[legacy]
            actions.append(f"removed antigravity_cli config entry {legacy}")
    if actions:
        config_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return actions


def _toml_header_path(line: str) -> tuple[str, ...] | None:
    stripped = line.strip()
    if not stripped.startswith("[") or stripped.startswith("[["):
        return None
    try:
        parsed = tomllib.loads(stripped)
    except tomllib.TOMLDecodeError:
        return None
    path: list[str] = []
    node: Any = parsed
    while isinstance(node, dict) and len(node) == 1:
        key, value = next(iter(node.items()))
        path.append(str(key))
        node = value
    if isinstance(node, dict) and not node and path:
        return tuple(path)
    return None


def _split_toml_blocks(text: str) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] = {"path": None, "lines": []}
    for line in text.splitlines(keepends=True):
        path = _toml_header_path(line) if line.lstrip().startswith("[") else None
        if path is not None:
            if current["path"] is not None or current["lines"]:
                blocks.append(current)
            current = {"path": path, "lines": [line]}
        else:
            current["lines"].append(line)
    if current["path"] is not None or current["lines"]:
        blocks.append(current)
    return blocks


def cleanup_codex_metadata(
    config: dict[str, Any], hcfg: dict[str, Any], legacy_ids: set[str]
) -> list[str]:
    """Remove obsolete Codex plugin tables, marketplaces, caches, and catalogs."""
    obsolete_marketplaces = set(hcfg.get("obsolete_marketplaces", []))
    if not legacy_ids and not obsolete_marketplaces:
        return []
    codex_home = expand_path(hcfg.get("codex_home", "$HOME/.codex"))
    actions: list[str] = []
    config_path = codex_home / "config.toml"
    marketplace_sources: dict[str, str] = {}
    if config_path.is_file():
        original = config_path.read_text(encoding="utf-8")
        kept: list[str] = []
        changed = False
        for block in _split_toml_blocks(original):
            path = block["path"]
            drop = False
            if path:
                if (
                    path[0] == "marketplaces"
                    and len(path) >= 2
                    and path[1] in obsolete_marketplaces
                ):
                    try:
                        parsed = tomllib.loads("".join(block["lines"]))
                        source = (
                            parsed.get("marketplaces", {})
                            .get(path[1], {})
                            .get("source")
                        )
                        if isinstance(source, str):
                            marketplace_sources[path[1]] = source
                    except tomllib.TOMLDecodeError:
                        pass
                    drop = True
                    actions.append(f"removed codex marketplace table {path[1]}")
                elif path[0] == "plugins" and len(path) >= 2:
                    selector = path[1]
                    plugin_name, sep, marketplace = selector.rpartition("@")
                    if sep and (
                        plugin_name in legacy_ids or marketplace in obsolete_marketplaces
                    ):
                        drop = True
                        actions.append(f"removed codex plugin table {selector}")
            if drop:
                changed = True
            else:
                kept.append("".join(block["lines"]))
        if changed:
            updated_text = "".join(kept)
            try:
                tomllib.loads(updated_text)
            except tomllib.TOMLDecodeError as exc:
                raise GovernorError(
                    f"Refusing to write invalid Codex config {config_path}: {exc}"
                ) from exc
            config_path.write_text(updated_text, encoding="utf-8")

    cache_root = codex_home / "plugins" / "cache"
    if cache_root.is_dir():
        for marketplace_dir in sorted(cache_root.iterdir()):
            if not marketplace_dir.is_dir() and not marketplace_dir.is_symlink():
                continue
            if marketplace_dir.name in obsolete_marketplaces:
                remove_path(marketplace_dir)
                actions.append(
                    f"removed codex marketplace cache {marketplace_dir.name}"
                )
                continue
            for legacy in sorted(legacy_ids):
                target = marketplace_dir / legacy
                if target.exists() or target.is_symlink():
                    remove_path(target)
                    actions.append(
                        f"removed codex cache {marketplace_dir.name}/{legacy}"
                    )
                    if marketplace_dir.is_dir() and not any(marketplace_dir.iterdir()):
                        marketplace_dir.rmdir()

    for marketplace_name, source in sorted(marketplace_sources.items()):
        catalog = expand_path(source) / ".agents" / "plugins" / "marketplace.json"
        if not catalog.is_file():
            continue
        try:
            data = json.loads(catalog.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("name") != marketplace_name:
            continue
        catalog.unlink()
        actions.append(f"removed codex marketplace catalog {catalog}")
        for directory in (catalog.parent, catalog.parent.parent):
            try:
                directory.rmdir()
            except OSError:
                pass
    return actions


def cleanup_harnesses(config: dict[str, Any]) -> dict[str, list[str]]:
    """Remove obsolete harness registration metadata left by plugin renames."""
    plugins_root = resolve_plugins_root(config)
    legacy_ids: set[str] = set()
    for plugin in config.get("plugins", []):
        legacy_ids.update(plugin.get("legacy_ids", []))
    report: dict[str, list[str]] = {}
    for harness_name, hcfg in config.get("harnesses", {}).items():
        if not hcfg.get("enabled", False):
            continue
        mode = hcfg.get("mode", "")
        actions: list[str] = []
        if harness_name == "hermes" and mode == "symlink":
            config_file = (
                expand_path(hcfg["config_file"])
                if hcfg.get("config_file")
                else expand_path(hcfg["plugins_dir"]).parent / "config.yaml"
            )
            actions.extend(cleanup_hermes_config(config_file, legacy_ids))
        elif harness_name == "pi" and mode == "local-package":
            actions.extend(cleanup_pi_metadata(config, hcfg, plugins_root))
        elif harness_name == "codex" and mode == "marketplace":
            actions.extend(cleanup_codex_metadata(config, hcfg, legacy_ids))
        elif harness_name == "antigravity_cli" and mode == "symlink":
            actions.extend(cleanup_antigravity_metadata(hcfg, legacy_ids))
        report[harness_name] = actions
    return report


def manifest_file(package: Path) -> Path:
    for relative in ("plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/plugin.json"):
        candidate = package / relative
        if candidate.is_file():
            return candidate
    raise GovernorError(f"Plugin manifest was not found in {package}")


def read_plugin_manifest(package: Path) -> dict[str, Any]:
    path = manifest_file(package)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise GovernorError(f"Invalid plugin manifest {path}: {exc}") from exc


def verify_plugin_structure(plugin: dict[str, Any], plugins_root: Path) -> int:
    if plugin.get("manage_only"):
        return 0
    package = package_directory(plugin, plugins_root)
    if not package.is_dir():
        raise GovernorError(f"Plugin package directory is missing: {package}")
    metadata = read_plugin_manifest(package)
    actual_name = metadata.get("name") or metadata.get("id")
    if actual_name != plugin["id"]:
        raise GovernorError(
            f"Plugin id mismatch at {package}: expected {plugin['id']}, found {actual_name}"
        )

    for value in plugin.get("required_files", []):
        target = relative_path(package, value, "Required plugin runtime file", plugins_root)
        if not target.is_file():
            raise GovernorError(f"Required plugin runtime file is missing: {target}")

    skills_path = metadata.get("skills", "./skills/")
    skills_dir = (package / skills_path.removeprefix("./")).resolve()
    require_inside(plugins_root, skills_dir, "Plugin skills")
    if not skills_dir.is_dir():
        raise GovernorError(f"Plugin skills directory is missing: {skills_dir}")
    skill_files = list(skills_dir.rglob("SKILL.md"))
    if not skill_files:
        raise GovernorError(f"Plugin contains no SKILL.md files: {skills_dir}")

    for command in plugin.get("runtime_commands", []):
        if not shutil.which(command):
            raise GovernorError(f"Required plugin runtime command is unavailable: {command}")
    return len(skill_files)


def run_manifest_commands(commands: list[Any], repo: Path, plugins_root: Path) -> None:
    for entry in commands:
        expect_stdout: str | None = None
        expect_stdout_regex: str | None = None
        if isinstance(entry, dict):
            cwd_value = entry.get("cwd", ".")
            argv = entry.get("argv", [])
            expect_stdout = entry.get("expect_stdout")
            expect_stdout_regex = entry.get("expect_stdout_regex")
        else:
            cwd_value = "."
            argv = entry
            expect_stdout = None
        cwd = relative_path(repo, cwd_value, "Plugin command working directory", plugins_root)
        if not argv:
            raise GovernorError("A plugin command entry is empty")
        argv_text = [str(item) for item in argv]
        capture = expect_stdout is not None or expect_stdout_regex is not None
        result = run_command(argv_text, cwd, capture=capture)
        if expect_stdout is not None:
            output_lines = {line.strip() for line in (result.stdout or "").splitlines()}
            if expect_stdout.strip() not in output_lines:
                raise GovernorError(
                    f"Command output mismatch for {command_text(argv_text)}: "
                    f"expected line {expect_stdout!r}, got {result.stdout!r}"
                )
        if expect_stdout_regex is not None:
            pattern = re.compile(expect_stdout_regex)
            if not any(pattern.search(line) for line in (result.stdout or "").splitlines()):
                raise GovernorError(
                    f"Command output mismatch for {command_text(argv_text)}: "
                    f"expected regex {expect_stdout_regex!r}, got {result.stdout!r}"
                )


def prepare_plugin(plugin: dict[str, Any], plugins_root: Path) -> None:
    repo = repo_directory(plugin, plugins_root)
    pnpm = plugin.get("pnpm")
    if not pnpm:
        run_manifest_commands(plugin.get("verify_commands", []), repo, plugins_root)
        remove_generated_paths(repo, plugin.get("generated_paths", []), plugins_root)
        return
    if pnpm.get("import_if_missing") and not (repo / "pnpm-lock.yaml").exists():
        if not (repo / "package-lock.json").is_file():
            raise GovernorError(f"pnpm lock import source is missing in {repo}")
        run_command(["pnpm", "import"], repo)
    if pnpm.get("update_compatible_dependencies"):
        run_command(["pnpm", "update", "--ignore-scripts"], repo)
    install = ["pnpm", "install", "--force", "--frozen-lockfile", "--package-import-method=copy"]
    for name in pnpm.get("allowed_builds", []):
        install.extend(["--allow-build", name])
    run_command(install, repo)
    run_manifest_commands(pnpm.get("verify_commands", []), repo, plugins_root)
    run_manifest_commands(pnpm.get("build_commands", []), repo, plugins_root)
    package = package_directory(plugin, plugins_root)
    for mapping in pnpm.get("package_copies", []):
        source = relative_path(repo, mapping["from"], "Plugin build input", plugins_root)
        destination = relative_path(repo, mapping["to"], "Plugin build output", plugins_root)
        if not source.exists():
            raise GovernorError(f"Plugin build input is missing: {source}")
        if source.is_dir():
            if destination.exists():
                shutil.rmtree(destination)
            shutil.copytree(source, destination, symlinks=False)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                destination.unlink()
            shutil.copy2(source, destination)
    run_manifest_commands(pnpm.get("package_commands", []), package, plugins_root)


def expand_plugin_vars(items: list[str], package_dir: Path) -> list[str]:
    root_str = str(package_dir.resolve())
    return [item.replace("${PLUGIN_ROOT}", root_str) for item in items]


def parse_hermes_enabled(plain_output: str, plugin_id: str) -> bool:
    for line in plain_output.splitlines():
        cols = line.strip().split()
        if not cols:
            continue
        if len(cols) >= 2 and cols[0] == plugin_id:
            return cols[1].lower() == "enabled"
        if cols[-1] == plugin_id:
            status = " ".join(cols[:-1]).lower()
            return status.startswith("enabled")
    return False


def is_pi_package_installed(agent_dir: Path, package_dir: Path) -> bool:
    settings_path = agent_dir / "settings.json"
    if not settings_path.is_file():
        return False
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    target = package_dir.resolve()
    for entry in settings.get("packages", []):
        source = entry.get("source") if isinstance(entry, dict) else entry
        if not isinstance(source, str):
            continue
        candidate = _resolve_pi_package_source(source, agent_dir)
        if candidate == target:
            return True
    return False


def is_pi_mcp_installed(
    agent_dir: Path,
    server_name: str,
    *,
    command: str | None = None,
    args: list[str] | None = None,
    cwd: str | None = None,
) -> bool:
    mcp_path = agent_dir / "mcp.json"
    if not mcp_path.is_file():
        return False
    try:
        data = json.loads(mcp_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    entry = data.get("mcpServers", {}).get(server_name)
    if not isinstance(entry, dict):
        return False
    if command is not None and entry.get("command") != command:
        return False
    if args is not None and entry.get("args") != args:
        return False
    if cwd is not None and entry.get("cwd") != cwd:
        return False
    return True


def codex_catalog_document(config: dict[str, Any]) -> dict[str, Any]:
    plugins_root = resolve_plugins_root(config)
    codex_cfg = config.get("harnesses", {}).get("codex", {})
    marketplace_name = codex_cfg.get("marketplace_name", "local-governor")
    display_name = codex_cfg.get("marketplace_display_name", "Local Plugins (Governor)")
    entries = []
    for plugin in config.get("plugins", []):
        if plugin.get("manage_only") or "codex" not in plugin.get("harnesses", []):
            continue
        package = package_directory(plugin, plugins_root)
        relative = package.relative_to(plugins_root).as_posix()
        entries.append(
            {
                "name": plugin["id"],
                "source": {"source": "local", "path": f"./{relative}"},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": plugin.get("category", "Developer Tools"),
            }
        )
    return {
        "name": marketplace_name,
        "interface": {"displayName": display_name},
        "plugins": entries,
    }


def write_codex_catalog(config: dict[str, Any]) -> Path:
    plugins_root = resolve_plugins_root(config)
    target = plugins_root / ".agents" / "plugins" / "marketplace.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(codex_catalog_document(config), indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    return target


def is_codex_plugin_installed(
    codex_home: Path,
    selector: str,
    *,
    plugin_id: str | None = None,
    marketplace: str | None = None,
    version: str | None = None,
) -> bool:
    config_path = codex_home / "config.toml"
    if not config_path.is_file():
        return False
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError:
        return False
    if not data.get("plugins", {}).get(selector, {}).get("enabled", False):
        return False
    if plugin_id and marketplace and version:
        cache_dir = codex_home / "plugins" / "cache" / marketplace / plugin_id / version
        return cache_dir.is_dir()
    return True


def install_harnesses(config: dict[str, Any]) -> dict[str, list[str]]:
    plugins_root = resolve_plugins_root(config)
    harnesses = config.get("harnesses", {})
    summary: dict[str, list[str]] = {}

    # 1. Hermes
    hermes_cfg = harnesses.get("hermes", {})
    if hermes_cfg.get("enabled") and shutil.which(hermes_cfg.get("cli", "hermes")):
        cli = hermes_cfg.get("cli", "hermes")
        listed = run_command(
            [cli, "plugins", "list", "--plain", "--no-bundled"],
            plugins_root,
            check=False,
            capture=True,
            env_extra={"COLUMNS": "200"},
        ).stdout or ""
        actions = []
        for plugin in config.get("plugins", []):
            if plugin.get("manage_only") or "hermes" not in plugin.get("harnesses", []):
                continue
            if parse_hermes_enabled(listed, plugin["id"]):
                actions.append(f"{plugin['id']}: enabled")
            else:
                run_command([cli, "plugins", "enable", plugin["id"]], plugins_root, check=True)
                actions.append(f"{plugin['id']}: enabled now")
        summary["hermes"] = actions

    # 2. Pi Coder
    pi_cfg = harnesses.get("pi", {})
    if pi_cfg.get("enabled") and shutil.which(pi_cfg.get("cli", "pi")):
        cli = pi_cfg.get("cli", "pi")
        agent_dir = expand_path(pi_cfg.get("agent_dir", "$HOME/.pi/agent"))
        actions = []
        for plugin in config.get("plugins", []):
            if plugin.get("manage_only") or "pi" not in plugin.get("harnesses", []):
                continue
            pkg = package_directory(plugin, plugins_root)
            if not is_pi_package_installed(agent_dir, pkg):
                run_command([cli, "install", str(pkg)], plugins_root, check=True)
                actions.append(f"{plugin['id']}: installed package")
            else:
                actions.append(f"{plugin['id']}: package ok")
            pi_mcp = plugin.get("pi_mcp")
            if pi_mcp:
                server_name = pi_mcp["name"]
                cwd_arg = expand_plugin_vars([pi_mcp.get("cwd", "${PLUGIN_ROOT}")], pkg)[0]
                cmd_args = expand_plugin_vars(pi_mcp.get("args", []), pkg)
                if not is_pi_mcp_installed(
                    agent_dir,
                    server_name,
                    command=pi_mcp["command"],
                    args=cmd_args,
                    cwd=cwd_arg,
                ):
                    argv = [cli, "mcp", "add", server_name, "--cwd", cwd_arg, "--", pi_mcp["command"], *cmd_args]
                    run_command(argv, plugins_root, check=True)
                    actions.append(f"{plugin['id']}: registered mcp {server_name}")
        summary["pi"] = actions

    # 3. Codex
    codex_cfg = harnesses.get("codex", {})
    if codex_cfg.get("enabled") and shutil.which(codex_cfg.get("cli", "codex")):
        cli = codex_cfg.get("cli", "codex")
        codex_home = expand_path(codex_cfg.get("codex_home", "$HOME/.codex"))
        marketplace = codex_cfg.get("marketplace_name", "local-governor")
        write_codex_catalog(config)
        run_command([cli, "plugin", "marketplace", "add", str(plugins_root)], plugins_root, check=True, timeout=120)
        actions = []
        for plugin in config.get("plugins", []):
            if plugin.get("manage_only") or "codex" not in plugin.get("harnesses", []):
                continue
            pkg = package_directory(plugin, plugins_root)
            version = str(read_plugin_manifest(pkg).get("version", ""))
            selector = f"{plugin['id']}@{marketplace}"
            if is_codex_plugin_installed(
                codex_home,
                selector,
                plugin_id=plugin["id"],
                marketplace=marketplace,
                version=version,
            ):
                actions.append(f"{selector}: installed")
            else:
                run_command([cli, "plugin", "add", selector], plugins_root, check=True, timeout=180)
                actions.append(f"{selector}: added")
        summary["codex"] = actions

    # 4. Antigravity CLI
    agy_cfg = harnesses.get("antigravity_cli", {})
    if agy_cfg.get("enabled") and shutil.which(agy_cfg.get("cli", "agy")):
        cli = agy_cfg.get("cli", "agy")
        listed_raw = run_command([cli, "plugin", "list", "--json"], plugins_root, check=False, capture=True).stdout or "[]"
        try:
            listed = json.loads(listed_raw)
        except json.JSONDecodeError:
            listed = []
        enabled_ids = {item.get("name") for item in listed if isinstance(item, dict) and item.get("enabled")}
        actions = []
        for plugin in config.get("plugins", []):
            if plugin.get("manage_only") or "antigravity_cli" not in plugin.get("harnesses", []):
                continue
            if plugin["id"] in enabled_ids:
                actions.append(f"{plugin['id']}: enabled")
            else:
                run_command([cli, "plugin", "enable", plugin["id"]], plugins_root, check=True)
                actions.append(f"{plugin['id']}: enabled now")
        summary["antigravity_cli"] = actions

    return summary


def print_status(config: dict[str, Any]) -> None:
    plugins_root = resolve_plugins_root(config)
    print(f"Governor plugins_root: {plugins_root}")
    for plugin in config.get("plugins", []):
        repo = repo_directory(plugin, plugins_root)
        pkg = package_directory(plugin, plugins_root)
        exists = repo.is_dir()
        head = git_output(repo, "rev-parse", "--short", "HEAD", check=False).strip() if exists else "missing"
        drift = check_submodule_updates(repo, plugin) if exists and plugin.get("check_submodules") else []
        drift_msg = f", {len(drift)} submodule(s) behind remote" if drift else ""
        print(f"- {plugin['id']} ({plugin.get('display_name', plugin['id'])}): {head} [{pkg}]{drift_msg}")


def verify_all(config: dict[str, Any], *, run_tests: bool = True) -> None:
    plugins_root = resolve_plugins_root(config)
    for plugin in config.get("plugins", []):
        repo = repo_directory(plugin, plugins_root)
        skill_count = verify_plugin_structure(plugin, plugins_root)
        if (repo / ".gitmodules").is_file():
            incomplete = parse_submodule_status(git_output(repo, "submodule", "status", "--recursive"))
            if incomplete:
                raise GovernorError("Submodules mismatch:\n" + "\n".join(incomplete))
            if plugin.get("check_submodules"):
                drift = check_submodule_updates(repo, plugin)
                if drift:
                    details = ", ".join(
                        f"{item['path']}={item['recorded']}->{item['remote']}" for item in drift
                    )
                    raise GovernorError(f"Submodule drift: {details}")
        if skill_count:
            print(f"Verified {plugin['id']} ({skill_count} skill(s))")
        else:
            print(f"Verified {plugin['id']} (managed repository)")
        if run_tests:
            commands = list(plugin.get("verify_commands", []))
            if plugin.get("pnpm"):
                commands += plugin["pnpm"].get("verify_commands", [])
            run_manifest_commands(commands, repo, plugins_root)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="governor",
        description="Governor: centralized multi-harness plugin & submodule manager.",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Path to governor.toml or .json")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Show plugin checkout, symlink, and submodule drift status")
    sub.add_parser("cleanup", help="Remove obsolete harness registration metadata and legacy state")

    p_sync = sub.add_parser("sync", help="Two-way sync plugin repositories and submodules")
    p_sync.add_argument("--update-submodules", action="store_true", help="Update tracked submodules to remote HEAD")
    p_sync.add_argument("--yes", action="store_true", help="Auto-confirm commit, tag, and push for local changes")
    p_sync.add_argument("--no-push", action="store_true", help="Detect and report local changes without committing or pushing")

    p_link = sub.add_parser("link", help="Create or repair symlinks for all enabled harnesses")
    p_link.add_argument("--force", action="store_true", help="Replace non-symlink paths if present")

    p_deploy = sub.add_parser("deploy", help="Sync, build, link, install across harnesses, and verify")
    p_deploy.add_argument("--no-install", action="store_true", help="Skip harness CLI installation steps")
    p_deploy.add_argument("--update-submodules", action="store_true", help="Update tracked submodules to remote HEAD")
    p_deploy.add_argument("--force", action="store_true", help="Replace non-symlink paths when linking")

    p_verify = sub.add_parser("verify", help="Validate plugin manifests, submodules, and test suites")
    p_verify.add_argument("--skip-tests", action="store_true", help="Validate structure only without running tests")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        config = load_config(args.config)
        plugins_root = resolve_plugins_root(config)
        if args.command == "status":
            print_status(config)
        elif args.command == "sync":
            reports = []
            for plugin in config["plugins"]:
                reports.append(
                    clone_or_update_plugin(
                        plugin,
                        plugins_root,
                        do_update_submodules=args.update_submodules,
                        auto_confirm=args.yes,
                        no_push=args.no_push,
                    )
                )
            print(json.dumps(reports, indent=2))
        elif args.command == "cleanup":
            report = cleanup_harnesses(config)
            print(json.dumps(report, indent=2))
        elif args.command == "link":
            report = link_harnesses(config, force=args.force)
            print(json.dumps(report, indent=2))
        elif args.command == "deploy":
            for plugin in config["plugins"]:
                clone_or_update_plugin(plugin, plugins_root, do_update_submodules=args.update_submodules)
                prepare_plugin(plugin, plugins_root)
            link_report = link_harnesses(config, force=args.force)
            print("Linked:", json.dumps(link_report, indent=2))
            cleanup_report = cleanup_harnesses(config)
            print("Cleaned:", json.dumps(cleanup_report, indent=2))
            if not args.no_install:
                install_report = install_harnesses(config)
                print("Installed:", json.dumps(install_report, indent=2))
            verify_all(config, run_tests=False)
        elif args.command == "verify":
            verify_all(config, run_tests=not args.skip_tests)
    except GovernorError as exc:
        print(f"governor: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
