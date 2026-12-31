import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import governor


class GovernorConfigTests(unittest.TestCase):
    def test_loads_toml_config_with_generic_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "governor.toml"
            cfg.write_text(
                'schema_version = 2\n'
                f'plugins_root = "{tmp}"\n'
                'allowed_git_prefixes = ["https://github.com/"]\n'
                f'[harnesses.hermes]\nenabled = true\nplugins_dir = "{tmp}/hermes"\nmode = "symlink"\n'
                '[[plugins]]\nid = "demo"\ndirectory = "demo"\npackage_path = "."\n'
                'repository = "https://github.com/someone/demo.git"\n',
                encoding="utf-8",
            )
            loaded = governor.load_config(cfg)
            self.assertEqual(loaded["plugins"][0]["id"], "demo")
            self.assertTrue(loaded["harnesses"]["hermes"]["enabled"])

    def test_loads_json_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "governor.json"
            cfg.write_text(
                json.dumps(
                    {
                        "schema_version": 2,
                        "plugins_root": tmp,
                        "allowed_git_prefixes": ["https://gitlab.com/"],
                        "harnesses": {},
                        "plugins": [
                            {
                                "id": "demo",
                                "directory": "demo",
                                "package_path": ".",
                                "repository": "https://gitlab.com/org/demo.git",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            loaded = governor.load_config(cfg)
            self.assertEqual(loaded["plugins"][0]["id"], "demo")

    def test_rejects_repository_outside_allowed_prefixes(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "governor.toml"
            cfg.write_text(
                'schema_version = 2\n'
                f'plugins_root = "{tmp}"\n'
                'allowed_git_prefixes = ["https://github.com/trusted/"]\n'
                '[[plugins]]\nid = "demo"\ndirectory = "demo"\npackage_path = "."\n'
                'repository = "https://github.com/untrusted/demo.git"\n',
                encoding="utf-8",
            )
            with self.assertRaises(governor.GovernorError):
                governor.load_config(cfg)

    def test_rejects_pinned_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "governor.toml"
            cfg.write_text(
                'schema_version = 2\n'
                f'plugins_root = "{tmp}"\n'
                '[[plugins]]\nid = "demo"\ndirectory = "demo"\npackage_path = "."\n'
                'repository = "https://github.com/someone/demo.git"\n'
                'tag = "v1.0.0"\n',
                encoding="utf-8",
            )
            with self.assertRaises(governor.GovernorError):
                governor.load_config(cfg)

    def test_default_branch_is_read_from_remote_head(self):
        output = "ref: refs/heads/trunk\tHEAD\n0123456789abcdef\tHEAD\n"
        self.assertEqual(governor.parse_default_branch(output), "trunk")

    def test_paths_outside_root_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "plugins"
            outside = Path(directory) / "outside"
            root.mkdir()
            outside.mkdir()
            with self.assertRaises(governor.GovernorError):
                governor.require_inside(root, outside, "plugin source")


class GovernorSymlinkTests(unittest.TestCase):
    def test_ensure_symlink_creates_idempotent_and_updates_stale_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target_a = root / "pkg_a"
            target_b = root / "pkg_b"
            target_a.mkdir()
            target_b.mkdir()
            link = root / "hermes" / "demo"

            self.assertEqual(governor.ensure_symlink(link, target_a), "created")
            self.assertEqual(link.resolve(), target_a)

            self.assertEqual(governor.ensure_symlink(link, target_a), "ok")

            self.assertEqual(governor.ensure_symlink(link, target_b), "updated")
            self.assertEqual(link.resolve(), target_b)

    def test_ensure_symlink_refuses_real_directory_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = root / "pkg"
            real_dir = root / "existing"
            target.mkdir()
            real_dir.mkdir()
            with self.assertRaises(governor.GovernorError):
                governor.ensure_symlink(real_dir, target, force=False)

    def test_link_harnesses_creates_plugin_and_skill_symlinks_and_cleans_obsolete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plugins_root = root / "plugins"
            pkg = plugins_root / "demo"
            skill_dir = pkg / "skills" / "greet"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text("---\nname: greet\n---\n", encoding="utf-8")
            (pkg / "plugin.json").write_text(json.dumps({"name": "demo", "version": "1.0.0"}), encoding="utf-8")

            hermes_dir = root / "hermes"
            hermes_dir.mkdir()
            obsolete = hermes_dir / "old-demo"
            obsolete.symlink_to(pkg)

            ide_skills = root / "ide-skills"

            config = {
                "plugins_root": str(plugins_root),
                "harnesses": {
                    "hermes": {
                        "enabled": True,
                        "plugins_dir": str(hermes_dir),
                        "mode": "symlink",
                        "remove_obsolete_links": ["old-demo"],
                    },
                    "antigravity_ide": {
                        "enabled": True,
                        "skills_dir": str(ide_skills),
                        "mode": "skill-symlink",
                    },
                },
                "plugins": [
                    {
                        "id": "demo",
                        "directory": "demo",
                        "package_path": ".",
                        "harnesses": ["hermes", "antigravity_ide"],
                    }
                ],
            }

            report = governor.link_harnesses(config)
            self.assertFalse(obsolete.exists() or obsolete.is_symlink())
            self.assertTrue((hermes_dir / "demo").is_symlink())
            self.assertEqual((hermes_dir / "demo").resolve(), pkg)
            self.assertTrue((ide_skills / "demo--greet").is_symlink())
            self.assertEqual((ide_skills / "demo--greet").resolve(), skill_dir)
            self.assertIn("hermes", report)


class GovernorCommandTests(unittest.TestCase):
    def test_command_environment_isolates_python_env(self):
        with mock.patch.dict(
            os.environ,
            {
                "PYTHONPATH": "/hermes/site-packages",
                "PYTHONHOME": "/hermes/python",
                "VIRTUAL_ENV": "/hermes/venv",
                "KEEP_ME": "1",
            },
            clear=False,
        ):
            uv_env = governor.command_environment(["uv", "run", "python"])
            python_env = governor.command_environment(["/opt/homebrew/bin/python3", "-V"])
            git_env = governor.command_environment(["git", "status"])

        for env in (uv_env, python_env):
            self.assertNotIn("PYTHONPATH", env)
            self.assertNotIn("PYTHONHOME", env)
            self.assertNotIn("VIRTUAL_ENV", env)
            self.assertEqual(env.get("PYTHONNOUSERSITE"), "1")
            self.assertEqual(env.get("KEEP_ME"), "1")
        self.assertEqual(git_env.get("PYTHONPATH"), "/hermes/site-packages")
        self.assertEqual(git_env.get("KEEP_ME"), "1")

    def test_run_manifest_commands_enforces_expected_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            governor.run_manifest_commands(
                [
                    {
                        "argv": [sys.executable, "-c", "print('specify 1.5.1')"],
                        "expect_stdout": "specify 1.5.1",
                    }
                ],
                root,
                root,
            )
            with self.assertRaises(governor.GovernorError):
                governor.run_manifest_commands(
                    [
                        {
                            "argv": [sys.executable, "-c", "print('specify 1.5.1.dev0')"],
                            "expect_stdout": "specify 1.5.1",
                        }
                    ],
                    root,
                    root,
                )


class GovernorSubmoduleTests(unittest.TestCase):
    def test_submodule_status_marks_uninitialized_and_mismatched_modules(self):
        result = governor.parse_submodule_status(
            "  0123456 upstream/one (heads/main)\n-0123456 upstream/two\n+0123456 upstream/three\n"
        )
        self.assertEqual(len(result), 2)

    def test_submodule_drift_detects_behind_commit(self):
        drift = governor.compute_submodule_drift(
            [
                {"path": "upstream/spec-kit-official", "recorded": "aaa111", "remote": "bbb222"},
                {"path": "upstream/spec-kit-brownfield", "recorded": "ccc333", "remote": "ccc333"},
            ]
        )
        self.assertEqual(len(drift), 1)
        self.assertEqual(drift[0]["path"], "upstream/spec-kit-official")

    def test_submodule_expectation_handles_skip_and_ref(self):
        plugin = {
            "submodule_policy": {
                "upstream/one": "skip",
                "upstream/two": "v1.5.1",
            }
        }
        self.assertIsNone(governor.submodule_expectation(plugin, "upstream/one"))
        self.assertEqual(governor.submodule_expectation(plugin, "upstream/two"), "v1.5.1")
        self.assertEqual(governor.submodule_expectation(plugin, "upstream/three"), "HEAD")

    def test_resolve_remote_ref_prefers_peeled_tag(self):
        with mock.patch.object(governor, "git_output") as git_output:
            git_output.side_effect = [
                "",
                "76b80b5f439b7413978c2b28c752a09f92918b3e\trefs/tags/v1.5.1^{}\n",
            ]
            self.assertEqual(
                governor.resolve_remote_ref(Path("/tmp"), "v1.5.1"),
                "76b80b5f439b7413978c2b28c752a09f92918b3e",
            )


class GovernorHarnessInstallTests(unittest.TestCase):
    def test_pi_package_detection_resolves_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            agent_dir = root / "pi-agent"
            agent_dir.mkdir()
            pkg = root / "plugins" / "demo"
            pkg.mkdir(parents=True)
            (agent_dir / "settings.json").write_text(
                json.dumps({"packages": ["npm:pi-rtk-optimizer", str(pkg)]}),
                encoding="utf-8",
            )
            self.assertTrue(governor.is_pi_package_installed(agent_dir, pkg))
            self.assertFalse(governor.is_pi_package_installed(agent_dir, root / "other"))

    def test_codex_catalog_uses_relative_paths_under_plugins_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            pkg = root / "demo"
            (pkg / "skills" / "demo").mkdir(parents=True)
            (pkg / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\n---\n", encoding="utf-8")
            (pkg / "plugin.json").write_text(
                json.dumps({"name": "demo", "version": "1.0.0"}),
                encoding="utf-8",
            )
            config = {
                "plugins_root": str(root),
                "harnesses": {
                    "codex": {
                        "enabled": True,
                        "marketplace_name": "local-governor",
                        "marketplace_display_name": "Local Plugins (Governor)",
                    }
                },
                "plugins": [
                    {
                        "id": "demo",
                        "directory": "demo",
                        "package_path": ".",
                        "category": "Developer Tools",
                        "harnesses": ["codex"],
                    }
                ],
            }
            catalog = governor.codex_catalog_document(config)
            self.assertEqual(catalog["name"], "local-governor")
            self.assertEqual(catalog["plugins"][0]["source"]["path"], "./demo")

    def test_pi_mcp_detection_checks_command_arguments_and_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp).resolve()
            (agent_dir / "mcp.json").write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "demo": {
                                "command": "uv",
                                "args": ["run", "/old/path"],
                                "cwd": "/old/path",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            self.assertTrue(
                governor.is_pi_mcp_installed(
                    agent_dir,
                    "demo",
                    command="uv",
                    args=["run", "/old/path"],
                    cwd="/old/path",
                )
            )
            self.assertFalse(
                governor.is_pi_mcp_installed(
                    agent_dir,
                    "demo",
                    command="uv",
                    args=["run", "/new/path"],
                    cwd="/new/path",
                )
            )

    def test_codex_plugin_installed_check_reads_config_toml(self):
        with tempfile.TemporaryDirectory() as tmp:
            codex_home = Path(tmp).resolve()
            (codex_home / "config.toml").write_text(
                '[plugins."spec-bbq@local-governor"]\nenabled = true\n',
                encoding="utf-8",
            )
            self.assertTrue(governor.is_codex_plugin_installed(codex_home, "spec-bbq@local-governor"))
            self.assertFalse(governor.is_codex_plugin_installed(codex_home, "missing@local-governor"))

    def test_hermes_enabled_parser_handles_plain_list(self):
        sample = "spec-bbq\tenabled\t0.6.1\nspit-roast\tdisabled\t0.1.0\n"
        self.assertTrue(governor.parse_hermes_enabled(sample, "spec-bbq"))
        self.assertFalse(governor.parse_hermes_enabled(sample, "spit-roast"))
        self.assertFalse(governor.parse_hermes_enabled(sample, "unknown"))
        actual = (
            "enabled      user     0.3.0    linkedin-manager\n"
            "enabled      git      0.7.0    spec-bbq\n"
            "not enabled  user     0.4.0    task-runner\n"
        )
        self.assertTrue(governor.parse_hermes_enabled(actual, "linkedin-manager"))
        self.assertTrue(governor.parse_hermes_enabled(actual, "spec-bbq"))
        self.assertFalse(governor.parse_hermes_enabled(actual, "task-runner"))

    def test_codex_plugin_installed_check_requires_cached_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            codex_home = Path(tmp).resolve()
            (codex_home / "config.toml").write_text(
                '[plugins."spec-bbq@local-governor"]\nenabled = true\n',
                encoding="utf-8",
            )
            cache = codex_home / "plugins" / "cache" / "local-governor" / "spec-bbq" / "0.7.0"
            cache.mkdir(parents=True)
            self.assertTrue(
                governor.is_codex_plugin_installed(
                    codex_home,
                    "spec-bbq@local-governor",
                    plugin_id="spec-bbq",
                    marketplace="local-governor",
                    version="0.7.0",
                )
            )
            self.assertFalse(
                governor.is_codex_plugin_installed(
                    codex_home,
                    "spec-bbq@local-governor",
                    plugin_id="spec-bbq",
                    marketplace="local-governor",
                    version="0.8.0",
                )
            )

    def test_expand_plugin_vars_substitutes_plugin_root(self):
        pkg = Path("/Users/demo/.agents/plugins/spec-bbq")
        expanded = governor.expand_plugin_vars(["run", "${PLUGIN_ROOT}/cmd/spec-bbq"], pkg)
        self.assertEqual(expanded, ["run", "/Users/demo/.agents/plugins/spec-bbq/cmd/spec-bbq"])


class GovernorCleanupTests(unittest.TestCase):
    def test_cleanup_hermes_config_removes_legacy_entries_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_file = Path(tmp).resolve() / "config.yaml"
            config_file.write_text(
                "plugins:\n"
                "  enabled:\n"
                "    - linkedin-chatgpt-adjunct\n"
                "    - linkedin-manager\n"
                "  disabled:\n"
                "    - long-running-tasks-plugin\n"
                "    - other\n"
                "  auto_apply: true\n"
                "other:\n"
                "  - linkedin-chatgpt-adjunct\n",
                encoding="utf-8",
            )
            legacy = {"linkedin-chatgpt-adjunct", "long-running-tasks-plugin"}
            actions = governor.cleanup_hermes_config(config_file, legacy)
            self.assertEqual(len(actions), 2)
            text = config_file.read_text(encoding="utf-8")
            self.assertIn("    - linkedin-manager\n", text)
            self.assertIn("    - other\n", text)
            self.assertIn("other:\n  - linkedin-chatgpt-adjunct\n", text)
            self.assertNotIn("- linkedin-chatgpt-adjunct\n", text.split("other:")[0])
            self.assertNotIn("- long-running-tasks-plugin\n", text)
            self.assertEqual(governor.cleanup_hermes_config(config_file, legacy), [])

    def test_cleanup_pi_metadata_rewrites_legacy_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plugins_root = root / "plugins"
            package = plugins_root / "linkedin-manager" / "plugins" / "linkedin-manager"
            skill = package / "skills" / "linkedin-manager" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("---\nname: linkedin-manager\n---\n", encoding="utf-8")
            extension = package / "extensions" / "linkedin-manager-pi.ts"
            extension.parent.mkdir(parents=True)
            extension.write_text("export {};\n", encoding="utf-8")
            agent_dir = root / "pi"
            agent_dir.mkdir()
            settings_path = agent_dir / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "packages": [
                            {
                                "source": str(package),
                                "skills": [
                                    "-skills/linkedin-adjunct/SKILL.md",
                                    "+skills/linkedin-manager/SKILL.md",
                                ],
                                "extensions": ["-extensions/linkedin-adjunct-pi.ts"],
                            },
                            {
                                "source": str(root / "other-package"),
                                "skills": ["-skills/linkedin-adjunct/SKILL.md"],
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            config = {
                "plugins_root": str(plugins_root),
                "plugins": [
                    {
                        "id": "linkedin-manager",
                        "directory": "linkedin-manager",
                        "package_path": "plugins/linkedin-manager",
                        "legacy_ids": ["linkedin-adjunct", "linkedin-chatgpt-adjunct"],
                    }
                ],
            }
            hcfg = {"enabled": True, "agent_dir": str(agent_dir), "mode": "local-package"}
            actions = governor.cleanup_pi_metadata(config, hcfg, plugins_root)
            self.assertEqual(len(actions), 2)
            data = json.loads(settings_path.read_text(encoding="utf-8"))
            entry = data["packages"][0]
            self.assertEqual(
                entry["skills"],
                ["-skills/linkedin-manager/SKILL.md", "+skills/linkedin-manager/SKILL.md"],
            )
            self.assertEqual(entry["extensions"], ["-extensions/linkedin-manager-pi.ts"])
            self.assertEqual(
                data["packages"][1]["skills"], ["-skills/linkedin-adjunct/SKILL.md"]
            )
            self.assertEqual(governor.cleanup_pi_metadata(config, hcfg, plugins_root), [])

    def test_cleanup_antigravity_metadata_removes_legacy_plugin_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plugins_dir = root / "config" / "plugins"
            plugins_dir.mkdir(parents=True)
            config_path = root / "config" / "config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "plugins": {
                            "long-running-tasks-plugin": {"enabled": False},
                            "linkedin-chatgpt-adjunct": {"enabled": False},
                            "spec-bbq": {"enabled": True},
                        }
                    }
                ),
                encoding="utf-8",
            )
            hcfg = {"enabled": True, "mode": "symlink", "plugins_dir": str(plugins_dir)}
            actions = governor.cleanup_antigravity_metadata(
                hcfg, {"long-running-tasks-plugin", "linkedin-chatgpt-adjunct"}
            )
            self.assertEqual(len(actions), 2)
            data = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(data["plugins"], {"spec-bbq": {"enabled": True}})
            self.assertEqual(
                governor.cleanup_antigravity_metadata(
                    hcfg, {"long-running-tasks-plugin", "linkedin-chatgpt-adjunct"}
                ),
                [],
            )

    def test_cleanup_codex_metadata_removes_legacy_marketplace_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            codex_home = root / "codex"
            old_source = root / "old-codex-home"
            catalog = old_source / ".agents" / "plugins" / "marketplace.json"
            catalog.parent.mkdir(parents=True)
            catalog.write_text(
                json.dumps({"name": "avery-codex-local", "plugins": []}),
                encoding="utf-8",
            )
            config_path = codex_home / "config.toml"
            config_path.parent.mkdir(parents=True)
            config_path.write_text(
                'model = "gpt"\n'
                "\n"
                "[marketplaces.local-governor]\n"
                'source_type = "local"\n'
                'source = "/tmp/plugins"\n'
                "\n"
                "[marketplaces.avery-codex-local]\n"
                'source_type = "local"\n'
                f'source = "{old_source}"\n'
                "\n"
                '[plugins."spec-bbq@local-governor"]\n'
                "enabled = true\n"
                "\n"
                '[plugins."linkedin-chatgpt-adjunct@avery-codex-local"]\n'
                "enabled = true\n"
                "\n"
                '[plugins."spec-bbq@avery-codex-local"]\n'
                "enabled = true\n"
                "\n"
                '[plugins."linkedin-adjunct@local-governor"]\n'
                "enabled = false\n"
                "\n"
                '[plugins."other@local-governor"]\n'
                "enabled = true\n",
                encoding="utf-8",
            )
            cache_root = codex_home / "plugins" / "cache"
            stale_market_cache = cache_root / "avery-codex-local" / "linkedin-chatgpt-adjunct" / "0.1.0"
            stale_id_cache = cache_root / "local-governor" / "linkedin-adjunct" / "0.1.0"
            active_cache = cache_root / "local-governor" / "spec-bbq" / "0.8.2"
            for directory in (stale_market_cache, stale_id_cache, active_cache):
                directory.mkdir(parents=True)
            hcfg = {
                "enabled": True,
                "mode": "marketplace",
                "codex_home": str(codex_home),
                "obsolete_marketplaces": ["avery-codex-local"],
            }
            legacy = {"linkedin-chatgpt-adjunct", "linkedin-adjunct"}
            actions = governor.cleanup_codex_metadata({}, hcfg, legacy)
            self.assertTrue(actions)
            data = tomllib.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(data["model"], "gpt")
            self.assertNotIn("avery-codex-local", data["marketplaces"])
            self.assertNotIn("linkedin-adjunct@local-governor", data["plugins"])
            self.assertIn("spec-bbq@local-governor", data["plugins"])
            self.assertIn("other@local-governor", data["plugins"])
            self.assertFalse(stale_market_cache.exists())
            self.assertFalse(stale_id_cache.exists())
            self.assertTrue(active_cache.is_dir())
            self.assertFalse(catalog.exists())
            self.assertFalse((old_source / ".agents").exists())
            self.assertEqual(governor.cleanup_codex_metadata({}, hcfg, legacy), [])

    def test_link_harnesses_removes_legacy_ids_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plugins_root = root / "plugins"
            pkg = plugins_root / "linkedin-manager"
            pkg.mkdir(parents=True)
            hermes_dir = root / "hermes"
            hermes_dir.mkdir()
            old_link = hermes_dir / "linkedin-adjunct"
            old_link.symlink_to(pkg)
            config = {
                "plugins_root": str(plugins_root),
                "harnesses": {
                    "hermes": {
                        "enabled": True,
                        "plugins_dir": str(hermes_dir),
                        "mode": "symlink",
                    }
                },
                "plugins": [
                    {
                        "id": "linkedin-manager",
                        "directory": "linkedin-manager",
                        "package_path": ".",
                        "legacy_ids": ["linkedin-adjunct"],
                        "harnesses": ["hermes"],
                    }
                ],
            }
            governor.link_harnesses(config)
            self.assertFalse(old_link.exists() or old_link.is_symlink())
            self.assertTrue((hermes_dir / "linkedin-manager").is_symlink())


def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=False)
    if result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {result.stdout}{result.stderr}")
    return result.stdout


def init_git_repo(path: Path, *, bare: bool = False) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    args = ["init", "--bare", "-b", "main"] if bare else ["init", "-b", "main"]
    subprocess.run(["git", *args, str(path)], check=True, capture_output=True, text=True)
    if not bare:
        run_git(path, "config", "user.email", "test@example.com")
        run_git(path, "config", "user.name", "Test User")
    return path


def make_seed_repo(root: Path, name: str = "demo") -> tuple[Path, Path]:
    origin = init_git_repo(root / f"{name}-origin.git", bare=True)
    seed = init_git_repo(root / f"{name}-seed")
    (seed / "README.md").write_text("seed\n", encoding="utf-8")
    run_git(seed, "add", "-A")
    run_git(seed, "commit", "-m", "chore: initial")
    run_git(seed, "tag", "-a", "v0.1.0", "-m", "v0.1.0")
    run_git(seed, "remote", "add", "origin", str(origin))
    run_git(seed, "push", "-u", "origin", "main")
    run_git(seed, "push", "origin", "refs/tags/v0.1.0")
    return origin, seed


def sync_test_plugin(origin: Path, root: Path) -> tuple[dict, Path]:
    plugins_root = root / "plugins"
    plugin = {
        "id": "demo",
        "directory": "demo",
        "package_path": ".",
        "repository": str(origin),
        "harnesses": ["hermes"],
        "check_submodules": False,
        "generated_paths": [],
        "verify_commands": [],
    }
    return plugin, plugins_root


class GovernorSyncTests(unittest.TestCase):
    def test_sync_fast_forwards_clean_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            origin, seed = make_seed_repo(root)
            plugin, plugins_root = sync_test_plugin(origin, root)
            first = governor.clone_or_update_plugin(plugin, plugins_root)
            self.assertEqual(first["status"], "synced")
            (seed / "next.txt").write_text("next\n", encoding="utf-8")
            run_git(seed, "add", "-A")
            run_git(seed, "commit", "-m", "docs: next")
            run_git(seed, "push", "origin", "main")
            second = governor.clone_or_update_plugin(plugin, plugins_root)
            self.assertEqual(second["status"], "fast-forwarded")
            repo = plugins_root / "demo"
            self.assertEqual(run_git(repo, "rev-parse", "HEAD").strip(), run_git(seed, "rev-parse", "HEAD").strip())

    def test_sync_publishes_on_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            origin, seed = make_seed_repo(root)
            plugin, plugins_root = sync_test_plugin(origin, root)
            governor.clone_or_update_plugin(plugin, plugins_root)
            repo = plugins_root / "demo"
            run_git(repo, "config", "user.email", "test@example.com")
            run_git(repo, "config", "user.name", "Test User")
            (repo / "local.txt").write_text("local\n", encoding="utf-8")
            with mock.patch("builtins.input", return_value="y"):
                report = governor.clone_or_update_plugin(plugin, plugins_root, interactive=True)
            self.assertEqual(report["action"], "published")
            self.assertEqual(report["tag"], "v0.1.1")
            origin_tag = subprocess.run(
                ["git", "--git-dir", str(origin), "rev-parse", "refs/tags/v0.1.1"],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(origin_tag.returncode, 0)
            # seed has not fetched the new tag, so verify through a fresh clone of origin.
            verifier = root / "verifier"
            subprocess.run(["git", "clone", str(origin), str(verifier)], check=True, capture_output=True, text=True)
            self.assertEqual(run_git(verifier, "rev-parse", "refs/tags/v0.1.1^{}").strip(), run_git(repo, "rev-parse", "HEAD").strip())

    def test_sync_skips_when_confirmation_declined(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            origin, seed = make_seed_repo(root)
            plugin, plugins_root = sync_test_plugin(origin, root)
            governor.clone_or_update_plugin(plugin, plugins_root)
            repo = plugins_root / "demo"
            (repo / "local.txt").write_text("local\n", encoding="utf-8")
            with mock.patch("builtins.input", return_value="n"):
                report = governor.clone_or_update_plugin(plugin, plugins_root, interactive=True)
            self.assertEqual(report["action"], "skipped")
            self.assertIn("?? local.txt", run_git(repo, "status", "--porcelain"))
            self.assertEqual(
                run_git(repo, "rev-parse", "HEAD").strip(),
                run_git(seed, "rev-parse", "HEAD").strip(),
            )

    def test_sync_diverged_is_skipped_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            origin, seed = make_seed_repo(root)
            plugin, plugins_root = sync_test_plugin(origin, root)
            governor.clone_or_update_plugin(plugin, plugins_root)
            repo = plugins_root / "demo"
            run_git(repo, "config", "user.email", "test@example.com")
            run_git(repo, "config", "user.name", "Test User")
            (repo / "local.txt").write_text("local\n", encoding="utf-8")
            run_git(repo, "add", "-A")
            run_git(repo, "commit", "-m", "feat: local change")
            local_head = run_git(repo, "rev-parse", "HEAD").strip()
            (seed / "remote.txt").write_text("remote\n", encoding="utf-8")
            run_git(seed, "add", "-A")
            run_git(seed, "commit", "-m", "feat: remote change")
            run_git(seed, "push", "origin", "main")
            remote_head = run_git(seed, "rev-parse", "HEAD").strip()
            report = governor.clone_or_update_plugin(plugin, plugins_root, interactive=True)
            self.assertEqual(report["status"], "diverged")
            self.assertEqual(report["action"], "skipped")
            self.assertEqual(run_git(repo, "rev-parse", "HEAD").strip(), local_head)
            origin_head = subprocess.run(
                ["git", "--git-dir", str(origin), "rev-parse", "refs/heads/main"],
                text=True, capture_output=True, check=True,
            ).stdout.strip()
            self.assertEqual(origin_head, remote_head)

    def test_semver_cadence(self):
        self.assertEqual(governor.next_semver_tag("v0.2.0", ["feat: add sync"]), "v0.3.0")
        self.assertEqual(governor.next_semver_tag("v0.2.0", ["fix: correct bug"]), "v0.2.1")
        self.assertEqual(governor.next_semver_tag("v0.2.0", ["feat!: drop legacy feature"]), "v0.3.0")
        self.assertEqual(governor.next_semver_tag("v0.2.0", ["chore: cleanup\n\nBREAKING CHANGE: removed"]), "v0.3.0")
        self.assertEqual(governor.next_semver_tag("v1.2.3", ["feat!: major"]), "v2.0.0")
        self.assertEqual(governor.next_semver_tag("v1.2.3", ["feat: minor"]), "v1.3.0")
        self.assertEqual(governor.next_semver_tag("v1.2.3", ["docs: patch"]), "v1.2.4")

    def test_latest_tag_submodule_refresh_updates_pin_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            kit_origin = init_git_repo(root / "kit-origin.git", bare=True)
            kit_seed = init_git_repo(root / "kit-seed")
            (kit_seed / "extension.yml").write_text("speckit_version: '>= 0.1.0'\n", encoding="utf-8")
            run_git(kit_seed, "add", "-A")
            run_git(kit_seed, "commit", "-m", "chore: v1.0.0")
            v100 = run_git(kit_seed, "rev-parse", "HEAD").strip()
            run_git(kit_seed, "tag", "-a", "v1.0.0", "-m", "v1.0.0")
            run_git(kit_seed, "remote", "add", "origin", str(kit_origin))
            run_git(kit_seed, "push", "-u", "origin", "main")
            run_git(kit_seed, "push", "origin", "refs/tags/v1.0.0")
            for version in ("1.2.0", "1.10.0"):
                (kit_seed / "extension.yml").write_text(f"speckit_version: '>= {version}'\n", encoding="utf-8")
                run_git(kit_seed, "add", "-A")
                run_git(kit_seed, "commit", "-m", f"chore: v{version}")
                run_git(kit_seed, "tag", "-a", f"v{version}", "-m", f"v{version}")
                run_git(kit_seed, "push", "origin", "main")
                run_git(kit_seed, "push", "origin", f"refs/tags/v{version}")
            v1100 = run_git(kit_seed, "rev-parse", "HEAD").strip()

            origin = init_git_repo(root / "demo-origin.git", bare=True)
            seed = init_git_repo(root / "demo-seed")
            run_git(seed, "config", "protocol.file.allow", "always")
            subprocess.run(
                ["git", "-c", "protocol.file.allow=always", "submodule", "add", str(kit_origin), "upstream/spec-kit-official"],
                cwd=seed, check=True, capture_output=True, text=True,
            )
            sub_dir = seed / "upstream" / "spec-kit-official"
            run_git(sub_dir, "checkout", "--detach", v100)
            run_git(seed, "add", "-A")
            run_git(seed, "commit", "-m", "chore: pin v1.0.0")
            (seed / "upstream-pins.json").write_text(
                json.dumps(
                    {
                        "spec-kit-official": {
                            "url": str(kit_origin),
                            "ref": "v1.0.0",
                            "commit": v100,
                        }
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            run_git(seed, "add", "-A")
            run_git(seed, "commit", "-m", "chore: add pins")
            run_git(seed, "tag", "-a", "v0.1.0", "-m", "v0.1.0")
            run_git(seed, "remote", "add", "origin", str(origin))
            run_git(seed, "push", "-u", "origin", "main")
            run_git(seed, "push", "origin", "refs/tags/v0.1.0")

            plugins_root = root / "plugins"
            repo = plugins_root / "demo"
            subprocess.run(
                ["git", "-c", "protocol.file.allow=always", "clone", "--recurse-submodules", str(origin), str(repo)],
                check=True, capture_output=True, text=True,
            )
            run_git(repo, "config", "user.email", "test@example.com")
            run_git(repo, "config", "user.name", "Test User")
            run_git(repo, "config", "protocol.file.allow", "always")
            run_git(repo / "upstream" / "spec-kit-official", "config", "protocol.file.allow", "always")
            plugin = {
                "id": "demo",
                "directory": "demo",
                "package_path": ".",
                "repository": str(origin),
                "harnesses": [],
                "check_submodules": True,
                "submodule_policy": {"upstream/spec-kit-official": "latest-tag"},
                "submodule_pin_file": "upstream-pins.json",
                "generated_paths": [],
                "verify_commands": [],
            }
            report = governor.clone_or_update_plugin(plugin, plugins_root, no_push=True)
            self.assertEqual(report["status"], "local-changes")
            self.assertEqual(report["action"], "pending")
            sub_head = run_git(repo / "upstream" / "spec-kit-official", "rev-parse", "HEAD").strip()
            self.assertEqual(sub_head, v1100)
            pins = json.loads((repo / "upstream-pins.json").read_text(encoding="utf-8"))
            self.assertEqual(pins["spec-kit-official"]["ref"], "v1.10.0")
            self.assertEqual(pins["spec-kit-official"]["commit"], v1100)

    def test_manage_only_skips_structure_and_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            hermes_dir = root / "hermes"
            config = {
                "plugins_root": str(root / "plugins"),
                "harnesses": {
                    "hermes": {
                        "enabled": True,
                        "plugins_dir": str(hermes_dir),
                        "mode": "symlink",
                    }
                },
                "plugins": [
                    {
                        "id": "governor",
                        "directory": "governor",
                        "package_path": ".",
                        "repository": "https://github.com/example/governor.git",
                        "harnesses": ["hermes"],
                        "manage_only": True,
                    }
                ],
            }
            self.assertEqual(governor.verify_plugin_structure(config["plugins"][0], root / "plugins"), 0)
            report = governor.link_harnesses(config)
            self.assertEqual(report["hermes"], [])
            self.assertFalse((hermes_dir / "governor").exists())
            catalog = governor.codex_catalog_document(
                {
                    "plugins_root": str(root / "plugins"),
                    "harnesses": {"codex": {"enabled": True}},
                    "plugins": [{**config["plugins"][0], "harnesses": ["codex"]}],
                }
            )
            self.assertEqual(catalog["plugins"], [])

    def test_expect_stdout_regex_support(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            governor.run_manifest_commands(
                [
                    {
                        "argv": [sys.executable, "-c", "print('specify 1.5.9')"],
                        "expect_stdout_regex": r"^specify \d+\.\d+\.\d+",
                    }
                ],
                root,
                root,
            )
            with self.assertRaises(governor.GovernorError):
                governor.run_manifest_commands(
                    [
                        {
                            "argv": [sys.executable, "-c", "print('specify dev')"],
                            "expect_stdout_regex": r"^specify \d+\.\d+\.\d+",
                        }
                    ],
                    root,
                    root,
                )


class GovernorWorkflowContractTests(unittest.TestCase):
    def test_standardized_agents_gitignore_and_spec_present(self):
        repo_root = Path(__file__).resolve().parent
        agents = (repo_root / "AGENTS.md").read_text(encoding="utf-8")
        for heading in (
            "## Core Architecture & Vocabulary",
            "## Toolchain & Verification Gates",
            "## Mandatory Task, Worktree, Merge & Semver Release Workflow",
        ):
            self.assertIn(heading, agents)
        gitignore = (repo_root / ".gitignore").read_text(encoding="utf-8").splitlines()
        for entry in (".worktrees/", ".task-runner/", "governor.toml"):
            self.assertIn(entry, gitignore)
        spec_dir = repo_root / "specs" / "001-standardized-workflow-directives"
        self.assertTrue((spec_dir / "spec.md").is_file())
        self.assertTrue((spec_dir / "tasks.md").is_file())

    def test_docs_site_blueprint_context_and_docstrings_contract(self):
        import ast

        repo_root = Path(__file__).resolve().parent
        context_md = repo_root / "CONTEXT.md"
        blueprint_md = repo_root / "docs" / "blueprints" / "README.md"
        astro_cfg = repo_root / "site" / "astro.config.mjs"
        pages_yml = repo_root / ".github" / "workflows" / "pages.yml"
        self.assertTrue(context_md.is_file(), "CONTEXT.md must exist")
        self.assertTrue(blueprint_md.is_file(), "docs/blueprints/README.md must exist")
        self.assertTrue(astro_cfg.is_file(), "site/astro.config.mjs must exist")
        self.assertTrue(pages_yml.is_file(), ".github/workflows/pages.yml must exist")

        astro_text = astro_cfg.read_text(encoding="utf-8")
        self.assertIn("https://averyfreeman.github.io", astro_text)
        self.assertIn("/plugin-governor", astro_text)
        self.assertIn("passthroughImageService", astro_text)

        pages_text = pages_yml.read_text(encoding="utf-8")
        for token in (
            "actions/upload-pages-artifact@v3",
            "actions/deploy-pages@v4",
            "site/pnpm-lock.yaml",
            "site/dist",
        ):
            self.assertIn(token, pages_text)

        tree = ast.parse((repo_root / "governor.py").read_text(encoding="utf-8"))
        public_nodes = [
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not node.name.startswith("_")
        ]
        self.assertGreaterEqual(len(public_nodes), 61)
        missing = [node.name for node in public_nodes if not ast.get_docstring(node)]
        self.assertEqual(missing, [], f"Public symbols missing docstrings: {missing}")


if __name__ == "__main__":
    unittest.main()
