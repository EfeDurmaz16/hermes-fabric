import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

base = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "fabric_plugin_test", base / "__init__.py"
)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
automatic = importlib.import_module(spec.name + ".automatic")


class Routing(unittest.TestCase):
    def test_only_confirmed_full_capacity(self):
        busy = dict(reachable=True, capacity_known=True, available_slots=0)
        self.assertTrue(automatic.full([busy]))
        self.assertFalse(automatic.full([]))
        self.assertFalse(automatic.full([dict(busy, reachable=False)]))
        self.assertFalse(automatic.full([busy, dict(busy, capacity_known=False)]))
        self.assertFalse(automatic.full([busy, dict(busy, available_slots=1)]))

    def test_duplicate_and_local_preference(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)

            def run():
                return automatic.run(
                    Mock(),
                    state,
                    "edit",
                    Mock(),
                    Mock(),
                    profile={},
                    path="one.py",
                    state=state,
                    key="approval",
                    journal=Mock(),
                    mode="",
                )

            with (
                patch.object(automatic.worker, "discover", return_value=[]),
                patch.object(automatic.worker, "run", return_value="local"),
                patch.object(automatic.pool, "proxies") as cloud,
            ):
                self.assertEqual(run(), "local")
                (state / "cloud-start").touch()
                with self.assertRaisesRegex(RuntimeError, "already reserved"):
                    run()
                cloud.assert_not_called()
