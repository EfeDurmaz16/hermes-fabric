import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import board

try:
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect
except ModuleNotFoundError as err:
    if err.name != "hermes_cli":
        raise
    kb = None


@unittest.skipIf(kb is None, "requires Hermes")
class BoardTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(
                os.environ,
                HERMES_HOME=home,
                HERMES_KANBAN_DB=str(Path(home) / "board.db"),
            )
        )
        self.conn = connect()
        self.addCleanup(self.conn.close)

    def card(self, **kwargs):
        return kb.create_task(self.conn, title="test", assignee="fabric", **kwargs)

    def test_dependencies(self):
        parent = self.card()
        child = self.card(parents=[parent])
        with self.assertRaises(board.CardUnavailable):
            board.run_card(child, lambda *_: self.fail())
        for task in [parent, child]:
            self.assertEqual(board.run_card(task, lambda *_: "tested"), "tested")
            self.assertEqual(kb.get_task(self.conn, task).status, "done")

    def test_other_lane(self):
        task = kb.create_task(self.conn, title="test", assignee="other")
        with self.assertRaises(board.CardUnavailable):
            board.run_card(task, lambda *_: self.fail())

    def test_cancel(self):
        def execute(task, check):
            check()
            self.assertTrue(
                kb.block_task(self.conn, task.id, expected_run_id=task.current_run_id)
            )
            with self.assertRaises(board.ClaimLost):
                check()
            return "late"

        card = self.card()
        with self.assertRaises(board.ClaimLost):
            board.run_card(card, execute)
        self.assertEqual(kb.get_task(self.conn, card).status, "blocked")

    def test_failed_job_blocks(self):
        task = self.card()
        with self.assertRaises(ValueError):
            board.run_card(task, lambda *_: "")
        self.assertEqual(kb.get_task(self.conn, task).status, "blocked")

    def test_heartbeat(self):
        import threading

        called = threading.Event()
        heartbeat = kb.heartbeat_claim

        def notify(*args, **kwargs):
            ok = heartbeat(*args, **kwargs)
            if ok:
                called.set()
            return ok

        def execute(task, check):
            self.assertTrue(called.wait(4))
            check()
            return "tested"

        with patch.dict(os.environ, HERMES_KANBAN_CLAIM_TTL_SECONDS="6"):
            with patch.object(kb, "heartbeat_claim", notify):
                board.run_card(self.card(), execute)

    def test_replaced_run(self):
        def execute(task, check):
            self.conn.execute("UPDATE tasks SET claim_expires=1 WHERE id=?", (task.id,))
            self.conn.commit()
            kb.release_stale_claims(self.conn)
            replacement = kb.claim_task(self.conn, task.id, claimer="replacement")
            self.assertIsNotNone(replacement)
            return "late"

        card = self.card()
        with self.assertRaises(board.ClaimLost):
            board.run_card(card, execute)
        self.assertEqual(kb.get_task(self.conn, card).claim_lock, "replacement")
