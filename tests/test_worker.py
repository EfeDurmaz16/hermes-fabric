import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import worker


class WorkerTests(unittest.TestCase):
    @patch.object(worker, "_call")
    def test_cancel(self, call):
        call.return_value = {"batch": "b", "jobs": ["j"]}
        check = Mock(side_effect=[None, InterruptedError()])
        with self.assertRaises(InterruptedError):
            worker.run(Path("."), "edit", check, print)
        call.assert_any_call(Path("."), "managed", "cancel", "j")

    @patch.object(worker, "_call")
    def test_patch(self, call):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args, data=None):
                subprocess.run(["git", *args], cwd=root, check=True, input=data)

            git("init", "-q")
            (root / "test.txt").write_text("one\ntwo")
            git("add", "test.txt")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "fixture",
            )
            meta = {"kind": "file", "mode": 420}
            change = {
                "path": "test.txt",
                "before": meta,
                "after": meta,
                "edit": {"line": 2, "removed": "two", "added": "three"},
            }
            row = {"job": "j", "input": {"job": "j"}, "changes": [change]}
            call.side_effect = [
                {"batch": "b", "jobs": ["j"]},
                {"outcomes": [{"job": "j", "state": "succeeded"}]},
                {"alternatives": [row]},
            ]
            result = worker.run(root, "edit", Mock(), Mock(), operation_key="k")
            self.assertNotIn("--capsule-auto", call.call_args_list[0].args)
            git("apply", "-", data=result.encode())
            self.assertEqual((root / "test.txt").read_text(), "one\nthree")
            row["input"] = None
            with self.assertRaises(ValueError):
                worker._patch(root, {"alternatives": [row]}, "j")

    @patch.object(worker, "_call")
    def test_timeout(self, call):
        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            {},
            {"outcomes": [{"job": "j", "state": "cancelled"}]},
        ]
        with self.assertRaises(TimeoutError):
            worker.run(Path("."), "edit", Mock(), Mock(), timeout=0)
        call.assert_any_call(Path("."), "managed", "cancel", "j")

    @patch.object(worker, "_call")
    def test_routed(self, call):
        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            {"outcomes": [{"job": "j", "state": "failed"}]},
        ]
        with self.assertRaisesRegex(RuntimeError, "failed"):
            worker.run(
                Path("temp"),
                "title",
                Mock(),
                Mock(),
                overflow="a" * 64,
                project=Path("repo"),
            )
        call.assert_any_call(Path("repo"), "run", "--approve", "a" * 64)
