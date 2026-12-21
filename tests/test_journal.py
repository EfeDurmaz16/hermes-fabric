import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from journal import owner, submit_once


class Recovery(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "card"
        self.submit = Mock(return_value={"batch": "batch", "jobs": ["job"]})

    def test_resume(self):
        for _ in range(2):
            with owner(self.root):
                self.assertEqual(
                    submit_once(self.root, "key", self.submit), ("batch", "job")
                )
        self.submit.assert_called_once()
        with owner(self.root), self.assertRaises(ValueError):
            submit_once(self.root, "other", self.submit)

    def test_ambiguous(self):
        self.submit.side_effect = TimeoutError
        with owner(self.root), self.assertRaises(TimeoutError):
            submit_once(self.root, "key", self.submit)
        with owner(self.root), self.assertRaisesRegex(RuntimeError, "Unknown"):
            submit_once(self.root, "key", self.submit)
        self.submit.assert_called_once()

    def test_one_supervisor(self):
        with owner(self.root), self.assertRaises(BlockingIOError), owner(self.root):
            self.fail()

    def test_no_shared_plan(self):
        from journal import reserve_plan

        reserve_plan(self.root, "route", "a")
        reserve_plan(self.root, "route", "a")
        with self.assertRaises(ValueError):
            reserve_plan(self.root, "route", "b")
