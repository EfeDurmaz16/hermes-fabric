"""Check CLI discovery through the installed Hermes executable."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class PluginDiscovery(unittest.TestCase):
    @unittest.skipUnless(shutil.which("hermes"), "requires hermes on PATH")
    def test_fabric_help(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / "plugins").mkdir()
            (home / "plugins" / "fabric").symlink_to(
                Path(__file__).resolve().parents[1], target_is_directory=True
            )
            (home / "config.yaml").write_text("plugins:\n  enabled: [fabric]\n")
            result = subprocess.run(
                ["hermes", "fabric", "--help"],
                cwd=home,
                env={
                    "PATH": os.environ["PATH"],
                    "HERMES_HOME": directory,
                    "HERMES_DISABLE_LAZY_INSTALLS": "1",
                    "UV_OFFLINE": "1",
                    "HOME": directory,
                },
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("hermes fabric", result.stdout)
