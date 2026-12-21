import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import board

try:
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect_closing
except ModuleNotFoundError as err:
    if err.name != "hermes_cli":
        raise
    kb = None


@unittest.skipIf(kb is None, "requires Hermes")
class WorkerEvents(unittest.TestCase):
    def test_visible_during_run_and_fenced_on_cancel(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(home) / "board.db"
        self.enterContext(
            patch.dict(os.environ, HERMES_HOME=home, HERMES_KANBAN_DB=str(path))
        )
        conn = self.enterContext(connect_closing(path))
        card = kb.create_task(conn, title="test", assignee="fabric")

        def events():
            return [e for e in kb.list_events(conn, card) if e.kind == "fabric_worker"]

        def execute(task, check):
            for _ in range(2):
                check.report("job", None, None, "parked")
            check.report("job", "attempt", "runner", "running")
            queued, running = events()
            self.assertIsNone(queued.payload["runner"])
            self.assertEqual(running.run_id, task.current_run_id)
            self.assertEqual(
                running.payload,
                dict(
                    lane="fabric",
                    job="job",
                    runner="runner",
                    attempt="attempt",
                    state="running",
                ),
            )
            with self.assertRaises(ValueError):
                check.report("job", "attempt", "runner\nsecret", "running")
            kb.block_task(conn, card, expected_run_id=task.current_run_id)
            check.report("job", "attempt", "runner", "succeeded")
            self.fail("accepted stale assignment")

        with self.assertRaises(board.ClaimLost):
            board.run_card(card, execute)
        self.assertEqual(len(events()), 2)
