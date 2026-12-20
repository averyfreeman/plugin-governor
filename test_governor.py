import json
import os
import subprocess
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main()
