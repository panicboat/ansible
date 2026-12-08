import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPOSITORY_ROOT / "roles" / "homebrew_cask" / "files" / "cask-repair.sh"


class CaskRepairTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        temporary_path = Path(self.temporary_directory.name)
        self.caskroom = temporary_path / "Caskroom"
        self.caskroom.mkdir()
        self.brew_log = temporary_path / "brew.log"
        self.binary_directory = temporary_path / "homebrew-bin"
        self.binary_directory.mkdir()
        self.cask_info = temporary_path / "cask-info.json"
        self.set_artifacts([])
        fake_bin = temporary_path / "bin"
        fake_bin.mkdir()
        fake_brew = fake_bin / "brew"
        fake_brew.write_text(
            f'#!/bin/sh\necho "$@" >> "{self.brew_log}"\n'
            f'[ "$1" = info ] && cat "{self.cask_info}"\n'
            "exit 0\n"
        )
        fake_brew.chmod(fake_brew.stat().st_mode | stat.S_IXUSR)
        self.environment = {**os.environ, "PATH": f"{fake_bin}:{os.environ['PATH']}"}

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_force_installs_cask_whose_caskroom_has_only_metadata(self):
        (self.caskroom / "orca" / ".metadata").mkdir(parents=True)

        result = self.run_repair("stablyai/orca/orca")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("REPAIRED", result.stdout)
        self.assertEqual(
            self.brew_calls(),
            ["info --json=v2 --cask stablyai/orca/orca", "install --cask --force stablyai/orca/orca"],
        )

    def test_moves_aside_unmanaged_binary_blocking_orphaned_cask(self):
        (self.caskroom / "antigravity-cli" / ".metadata").mkdir(parents=True)
        blocking_binary = self.binary_directory / "agy"
        blocking_binary.write_text("self-updated binary\n")
        self.set_artifacts([{"command_wrapper": ["agy", {}], "target": str(blocking_binary)}])

        result = self.run_repair("antigravity-cli")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(blocking_binary.exists())
        backups = list(self.binary_directory.glob("agy.bak.*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "self-updated binary\n")
        self.assertEqual(self.brew_calls()[-1], "install --cask --force antigravity-cli")

    def test_keeps_symlinked_binary_for_brew_force_to_overwrite(self):
        (self.caskroom / "codexbar" / ".metadata").mkdir(parents=True)
        symlinked_binary = self.binary_directory / "codexbar"
        symlinked_binary.symlink_to(self.caskroom / "codexbar" / "0.1.0" / "codexbar")
        self.set_artifacts([{"binary": ["codexbar", {}], "target": str(symlinked_binary)}])

        result = self.run_repair("codexbar")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(symlinked_binary.is_symlink())
        self.assertEqual(list(self.binary_directory.glob("codexbar.bak.*")), [])

    def test_reinstalls_cask_with_broken_artifact_symlink(self):
        version_directory = self.caskroom / "codex" / "1.0.0"
        version_directory.mkdir(parents=True)
        (version_directory / "codex").symlink_to(version_directory / "missing")

        result = self.run_repair("codex")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("REPAIRED", result.stdout)
        self.assertEqual(self.brew_calls(), ["reinstall --cask codex"])

    def test_follows_aliased_caskroom_directory(self):
        (self.caskroom / "gcloud-cli" / ".metadata").mkdir(parents=True)
        (self.caskroom / "google-cloud-sdk").symlink_to(self.caskroom / "gcloud-cli")

        result = self.run_repair("google-cloud-sdk")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.brew_calls()[-1], "install --cask --force google-cloud-sdk")

    def test_leaves_healthy_cask_untouched(self):
        version_directory = self.caskroom / "slack" / "4.0.0"
        version_directory.mkdir(parents=True)
        (version_directory / "target").write_text("artifact\n")
        (version_directory / "slack").symlink_to(version_directory / "target")
        (self.caskroom / "slack" / ".metadata").mkdir()

        result = self.run_repair("slack")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("REPAIRED", result.stdout)
        self.assertEqual(self.brew_calls(), [])

    def test_leaves_absent_cask_to_the_install_task(self):
        result = self.run_repair("raycast")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("REPAIRED", result.stdout)
        self.assertEqual(self.brew_calls(), [])

    def run_repair(self, cask):
        return subprocess.run(
            ["bash", str(SCRIPT_PATH), str(self.caskroom), cask],
            env=self.environment,
            text=True,
            capture_output=True,
        )

    def set_artifacts(self, artifacts):
        self.cask_info.write_text(json.dumps({"formulae": [], "casks": [{"artifacts": artifacts}]}))

    def brew_calls(self):
        if not self.brew_log.exists():
            return []
        return self.brew_log.read_text().splitlines()


if __name__ == "__main__":
    unittest.main()
