"""Explicit, single card dispatch for Hermes Kanban."""

import re
import threading
import time
import uuid


class CardUnavailable(RuntimeError):
    pass


class ClaimLost(RuntimeError):
    pass


def run_card(task_id, execute, *, board=None):
    """Execute one opted in card. Poll check before effects and during work."""
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect_closing

    path = kb.kanban_db_path(board=board)
    lock = f"fabric:{uuid.uuid4().hex}"
    with connect_closing(path) as conn:
        task = kb.claim_task(conn, task_id, claimer=lock, expect_assignee="fabric")
        if not task or task.current_run_id is None:
            raise CardUnavailable(
                "Expected a ready card assigned to fabric with completed parents"
            )
        run = task.current_run_id
        stop = threading.Event()
        lost = threading.Event()

        def require_claim(reader):
            if lost.is_set() or stop.is_set():
                raise ClaimLost(task_id)
            current = kb.get_task(reader, task_id)
            if not (
                current
                and current.status == "running"
                and current.assignee == "fabric"
                and current.claim_lock == lock
                and current.current_run_id == run
                and (current.claim_expires or 0) > time.time()
                and not kb.unsatisfied_parents(reader, task_id)
            ):
                lost.set()
                raise ClaimLost(task_id)

        def check():
            with connect_closing(path) as reader:
                require_claim(reader)

        previous = None

        def report(job, attempt, runner, state):
            """Record only assignment transitions, never logs or claim tokens."""
            nonlocal previous
            fields = (job, attempt, runner, state)
            if fields == previous:
                return
            if (
                not job
                or not state
                or any(
                    value is not None
                    and (
                        not isinstance(value, str)
                        or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value)
                    )
                    for value in fields
                )
            ):
                raise ValueError("Invalid worker assignment")
            with kb.write_txn(conn):
                require_claim(conn)
                kb._append_event(
                    conn,
                    task_id,
                    "fabric_worker",
                    dict(
                        job=job,
                        attempt=attempt,
                        runner=runner,
                        state=state,
                        lane="fabric",
                    ),
                    run_id=run,
                )
            previous = fields

        check.report = report

        def heartbeat():
            try:
                with connect_closing(path) as writer:
                    while not stop.wait(interval):
                        check()
                        if not kb.heartbeat_claim(writer, task_id, claimer=lock):
                            lost.set()
                            return
            except Exception:
                lost.set()

        interval = min(10, max(0.1, (task.claim_expires - time.time()) / 3))
        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        try:
            check()
            summary = execute(task, check)
            if not isinstance(summary, str) or not summary.strip():
                raise ValueError("Missing completion evidence")
            check()
            if not kb.complete_task(conn, task_id, result=summary, expected_run_id=run):
                raise ClaimLost(task_id)
            return summary
        except ClaimLost:
            raise
        except BaseException:
            check()
            kb.block_task(
                conn,
                task_id,
                expected_run_id=run,
                reason="Fabric execution interrupted. Check effects before retry.",
            )
            raise
        finally:
            stop.set()
            thread.join()
