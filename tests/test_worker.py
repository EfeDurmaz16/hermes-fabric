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
            worker.run(call, Path("."), "edit", check, print)
        call.assert_any_call(Path("."), "managed", "cancel", "j")

    @patch.object(worker, "_call")
    def test_late_success_does_not_cancel_or_publish(self, call):
        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            {"outcomes": [{"job": "j", "state": "succeeded"}]},
        ]
        with self.assertRaises(InterruptedError):
            worker.run(
                call,
                Path("."),
                "edit",
                Mock(side_effect=[None, InterruptedError()]),
                print,
            )
        self.assertEqual([c.args[1] for c in call.call_args_list], ["run", "ps"])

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
            result = worker.run(call, root, "edit", Mock(), Mock(), operation_key="k")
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
            {"outcomes": [{"job": "j", "state": "running"}]},
            {},
            {"outcomes": [{"job": "j", "state": "cancelled"}]},
        ]
        with self.assertRaises(TimeoutError):
            worker.run(call, Path("."), "edit", Mock(), Mock(), timeout=0)
        call.assert_any_call(Path("."), "managed", "cancel", "j")

    @patch.object(worker, "_call")
    def test_routed(self, call):
        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            {"outcomes": [{"job": "j", "state": "failed"}]},
        ]
        with self.assertRaisesRegex(RuntimeError, "failed"):
            worker.run(
                call,
                Path("temp"),
                "title",
                Mock(),
                Mock(),
                overflow="a" * 64,
                project=Path("repo"),
            )
        call.assert_any_call(Path("repo"), "run", "--approve", "a" * 64)

    @patch("worker.time.sleep")
    @patch.object(worker, "_call")
    def test_recover_from_exact_acknowledgement_once(self, call, sleep):
        lost = {"outcomes": [{"job": "j", "state": "unknown", "attempt": "a"}]}
        info = {
            "job": {
                "job": "j",
                "revision": "9",
                "attempts": [
                    {"status": "unknown", "attempt": "a", "last_checkpoint": "cut"}
                ],
            }
        }
        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            lost,
            info,
            {
                "inspection": {
                    **info["job"],
                    "evidence": [
                        dict(seq=3, kind="checkpoint", attempt="a", ref="unconfirmed"),
                        dict(seq=2, kind="checkpoint_ack", attempt="a", ref="cut"),
                        dict(seq=1, kind="checkpoint_ack", attempt="a", ref="older"),
                    ],
                }
            },
            {},
            lost,
            {"outcomes": [{"job": "j", "state": "failed"}]},
        ]
        with self.assertRaisesRegex(RuntimeError, "job failed"):
            worker.run(call, Path("."), "task", Mock(), Mock(), replay_safe=True)
        call.assert_any_call(
            Path("."),
            "managed",
            "recover",
            "j",
            "--attempt",
            "a",
            "--expected-revision",
            "9",
            "--from",
            "cut",
            "--operation-key",
            "resume-j",
        )
        self.assertEqual(sum("recover" in c.args for c in call.call_args_list), 1)

    @patch.object(worker, "_call")
    def test_no_replay_without_acknowledged_cut(self, call):
        attempt = {
            "status": "unknown",
            "attempt": "a",
            "initial_checkpoint": "bootstrap",
        }
        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            {"outcomes": [{"job": "j", "state": "unknown", "attempt": "a"}]},
            {"job": {"job": "j", "revision": "9", "attempts": [attempt]}},
            {"inspection": {"attempts": [attempt]}},
            {"outcomes": [{"job": "j", "state": "running"}]},
            {},
            {"outcomes": [{"job": "j", "state": "cancelled"}]},
        ]
        with self.assertRaisesRegex(RuntimeError, "No acknowledged"):
            worker.run(call, Path("."), "task", Mock(), Mock(), replay_safe=True)
        self.assertFalse(any("recover" in c.args for c in call.call_args_list))

    @patch("worker.time.sleep")
    @patch.object(worker, "_call")
    def test_default_no_recovery(self, call, sleep):
        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            {"outcomes": [{"job": "j", "state": "unknown", "attempt": "a"}]},
            {"outcomes": [{"job": "j", "state": "failed"}]},
        ]
        with self.assertRaisesRegex(RuntimeError, "job failed"):
            worker.run(call, Path("."), "task", Mock(), Mock())
        self.assertFalse(any("managed" in c.args for c in call.call_args_list))

    @patch("worker.shutil.which", return_value="/bin/fabric")
    @patch("worker.subprocess.check_output")
    def test_old_binary(self, version, which):
        version.return_value = b"fabric 0.1.0"
        with self.assertRaisesRegex(SystemExit, "0.1.0.*FABRIC_BIN"):
            worker.preflight()
        version.return_value = b"0.5.0"
        worker.preflight()

    @patch("worker.shutil.which", return_value="bin/fabric")
    @patch("worker.subprocess.check_output", return_value=b"0.5.0")
    @patch("worker.subprocess.run")
    def test_preflight_binds_executable(self, run, version, which):
        run.return_value = subprocess.CompletedProcess([], 0, b"{}")
        call = worker.preflight()
        with patch.dict("os.environ", {"FABRIC_BIN": "other"}):
            call(Path("project"), "ps", "batch")
        expected = str(Path("bin/fabric").resolve())
        self.assertEqual(version.call_args.args[0][0], expected)
        self.assertEqual(run.call_args.args[0][0], expected)

    @patch("worker.shutil.which", return_value=None)
    def test_missing_binary(self, which):
        with self.assertRaisesRegex(SystemExit, "not found"):
            worker.preflight()

    @patch("worker.time.sleep")
    @patch.object(worker, "_call")
    def test_first_activity_once_per_attempt(self, call, sleep):
        def event(attempt, state="running"):
            return {
                "outcomes": [
                    dict(
                        job="j",
                        attempt=attempt,
                        state=state,
                        first_activity=dict(
                            kind="tool_started", launch_elapsed_ms=32, text="private"
                        ),
                        activity=dict(state="private"),
                    )
                ]
            }

        call.side_effect = [
            {"batch": "b", "jobs": ["j"]},
            event("A"),
            event("A"),
            event("B", "failed"),
        ]
        lines = []
        with self.assertRaisesRegex(RuntimeError, "job failed"):
            worker.run(call, Path("."), "task", Mock(), lines.append)
        self.assertEqual(
            lines.count("Fabric j first activity: tool started at 32 ms"), 2
        )
        self.assertNotIn("private", str(lines))
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [0.1, 0.2])

    @patch.object(worker, "_call")
    def test_skip_activity_from_different_attempt(self, call):
        record = {
            "job": "j",
            "primary_task": "t",
            "attempts": [
                dict(attempt="old", task="t", activity={"state": "generating"})
            ],
        }
        call.return_value = {"job": {"job": record}}
        row = dict(state="running", attempt="active")
        self.assertEqual(worker._activity(call, Path("."), "j", row), {})
        record["attempts"][0]["attempt"] = "active"
        self.assertEqual(
            worker._activity(call, Path("."), "j", row)["activity"]["state"],
            "generating",
        )
