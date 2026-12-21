"""Check the final write race using two real Hermes board connections."""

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
class BoardWriteRaceTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(
                os.environ,
                HERMES_HOME=home,
                HERMES_KANBAN_DB=str(Path(home) / "board.db"),
            )
        )
        self.operator = connect()
        self.addCleanup(self.operator.close)
        self.card = kb.create_task(self.operator, title="race", assignee="fabric")

    def interleave(self, action):
        complete = kb.complete_task

        def race(conn, card, **kwargs):
            # The supervisor has already passed its last read. Race its SQL CAS.
            action()
            return complete(conn, card, **kwargs)

        with patch.object(kb, "complete_task", race):
            with self.assertRaises(board.ClaimLost):
                board.run_card(self.card, lambda *_: "late output")
        return kb.get_task(self.operator, self.card)

    def test_archive_at_final_write(self):
        task = self.interleave(
            lambda: self.assertTrue(kb.archive_task(self.operator, self.card))
        )
        self.assertEqual(task.status, "archived")
        self.assertFalse(task.result)

    def test_replacement_wins_at_final_write_and_replay_is_rejected(self):
        complete = kb.complete_task

        def replace():
            self.assertTrue(kb.reclaim_task(self.operator, self.card))
            new = kb.claim_task(self.operator, self.card, claimer="replacement")
            self.assertTrue(
                complete(
                    self.operator,
                    self.card,
                    result="accepted",
                    expected_run_id=new.current_run_id,
                )
            )

        task = self.interleave(replace)
        self.assertEqual(task.status, "done")
        self.assertEqual(task.result, "accepted")
        with self.assertRaises(board.CardUnavailable):
            board.run_card(self.card, lambda *_: self.fail("replayed completed card"))
