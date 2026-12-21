import unittest
from pathlib import Path
from unittest.mock import Mock

from overflow import preview


class OverflowTests(unittest.TestCase):
    def setUp(self):
        self.node = "fab1" + "a" * 52
        self.plan = "a" * 64
        self.args = (Path("."), "edit", self.node, self.plan, "model", ["b", "a"])
        self.route = dict(
            primary=self.node,
            model="model",
            goal_indices=[0],
            replay_safe=True,
            max_starts=1,
        )
        self.result = dict(
            submitted=False,
            goals=["edit"],
            model="model",
            scope={"goals": [["a", "b"]]},
            files=["a", "b", "c"],
            automatic=self.route,
            digest="b" * 64,
        )

    def test_select_only(self):
        call = Mock(return_value=self.result)
        self.assertEqual(preview(call, *self.args), "b" * 64)
        call.assert_called_once_with(
            Path("."),
            "run",
            "--from-plan",
            self.plan,
            "--capsule-auto",
            self.node,
            "--eligible-goal",
            "1",
            "--replay-safe",
        )

    def test_mismatch(self):
        changes = [
            dict(submitted=True),
            dict(goals=["different"]),
            dict(model="other"),
            dict(scope={"goals": [["a", "b", "c"]]}),
            dict(files=["a"]),
            dict(capsule={}),
            dict(digest=self.plan),
            dict(digest="bad"),
        ]
        for field, value in dict(
            primary="pool",
            model="other",
            max_starts=2,
            goal_indices=[1],
            replay_safe=False,
        ).items():
            changes.append(dict(automatic={**self.route, field: value}))
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                preview(Mock(return_value={**self.result, **change}), *self.args)

    def test_required_inputs(self):
        call = Mock()
        for i, value in [
            (1, "edit\nbody"),
            (2, "pool"),
            (3, "--help"),
            (4, ""),
            (5, []),
        ]:
            with self.assertRaises(ValueError):
                preview(call, *self.args[:i], value, *self.args[i + 1 :])
        call.assert_not_called()
