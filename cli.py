"""Review and dispatch one explicit Kanban card."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

from . import board, worker
from .workspace import Workspace


def configure(parser):
    parser.add_argument("--file", action="append", default=[])
    parser.add_argument("card", nargs="?")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--board", dest="fabric_board")
    parser.add_argument("--approve", metavar="SHA256")
    parser.add_argument(
        "--overflow", metavar="NODE", help="Allow paid replay safe Capsule execution"
    )
    parser.set_defaults(func=main)


def main(args):
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect_closing

    if not args.card:
        print(worker.discover())
        return
    db = kb.kanban_db_path(board=args.fabric_board)
    repo = args.repo.resolve()

    def describe(task, head):
        goal = "\n\n".join(filter(None, [task.title, task.body]))
        payload = [str(db), task.id, str(repo), head, goal, args.overflow, args.file]
        return goal, hashlib.sha256(json.dumps(payload).encode()).hexdigest()

    with connect_closing(db) as conn:
        card = kb.get_task(conn, args.card)
        if not card or card.assignee != "fabric" or card.status != "ready":
            raise SystemExit("Select a ready card assigned to fabric.")
        head = subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "HEAD"], text=True
        ).strip()
        goal, digest = describe(card, head)
    if not args.approve:
        print("Files:", repr(args.file or "all tracked files"))
        print(f"{repo} @ {head}\n{goal!r}\nCapsule overflow: {args.overflow!r}")
        print("Review all tracked files and worker permissions. Codex may incur costs.")
        print(f"Repeat with --approve {digest}")
        return
    if args.approve != digest:
        raise SystemExit("Preview changed. Review again.")

    def execute(task, check):
        key = f"{digest}-{task.current_run_id}"
        root = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
        state = root / "fabric-results" / key
        with Workspace(repo, state, args.file) as work:
            if describe(task, work.head)[1] != digest:
                raise RuntimeError("Approved inputs changed")
            check()
            patch = worker.run(
                work.path, goal, check, print, overflow=args.overflow, operation_key=key
            )
            check()
            if not patch.strip():
                raise RuntimeError("No edits returned")
            subprocess.run(
                ["git", "apply", "--index", "-"],
                cwd=work.path,
                input=patch.encode(),
                check=True,
            )
            check()
            sha = work.save()
            (state / "result.patch").write_bytes(patch.encode())
            return f"Review {state / 'result.patch'} (workspace sha256 {sha})"

    print(board.run_card(args.card, execute, board=args.fabric_board))
