"""Review and dispatch one explicit Kanban card."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

from . import board, worker
from .journal import owner, reserve_plan, submit_once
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
    parser.add_argument(
        "--replay-safe",
        action="store_true",
        help="Allow one restart from an acknowledged workspace after worker loss",
    )
    parser.add_argument("--fabric-plan")
    parser.add_argument("--fabric-model")
    parser.set_defaults(func=main)


def main(args):
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect_closing

    if not args.card:
        for item in worker.discover():
            status = "reachable" if item["reachable"] else "unreachable"
            slots = "unknown"
            if item["capacity_known"]:
                slots = f"{item['available_slots']}/{item['configured_slots']}"
            print(f"{item['node']}  {status}  free slots: {slots}")
        return
    db = kb.kanban_db_path(board=args.fabric_board)
    repo = args.repo.resolve()

    options = (args.overflow, args.fabric_plan, args.fabric_model)
    if any(value is not None for value in options) and not (all(options) and args.file):
        raise SystemExit(
            "Overflow requires --overflow NODE, --fabric-plan, --fabric-model and --file"
        )

    def describe(task, head):
        goal = "\n\n".join(filter(None, [task.title, task.body]))
        payload = [
            str(db),
            task.id,
            str(repo),
            head,
            goal,
            options,
            sorted(args.file),
            routed,
            os.environ.get("FABRIC_HOME"),
            str(Path.home()),
        ]
        if args.replay_safe:
            payload.append("replay-safe-v1")
        return goal, hashlib.sha256(json.dumps(payload).encode()).hexdigest()

    routed = None
    with connect_closing(db) as conn:
        card = kb.get_task(conn, args.card)
        if not card or card.assignee != "fabric" or card.status != "ready":
            raise SystemExit("Select a ready card assigned to fabric.")
        head = subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "HEAD"], text=True
        ).strip()
        goal, digest = describe(card, head)
    if args.overflow:
        from .overflow import preview

        routed = preview(
            worker._call,
            repo,
            goal,
            args.overflow,
            args.fabric_plan,
            args.fabric_model,
            args.file,
        )
        goal, digest = describe(card, head)
    if not args.approve:
        if args.replay_safe:
            print(
                "Allows checkpoint and replay. Only approve tasks without external effects."
            )
        print("Files:", repr(args.file or "all tracked files"))
        print(f"{repo} @ {head}\n{goal!r}\nCapsule overflow: {args.overflow!r}")
        if routed:
            print(
                f"Model: {args.fabric_model!r}. Routed plan: {routed}. Approving allows paid overflow and checkpoint replay."
            )
        print("Review all tracked files and worker permissions. Codex may incur costs.")
        print(f"Repeat with --approve {digest}")
        return
    if args.approve != digest:
        raise SystemExit("Preview changed. Review again.")

    def execute(task, check):
        key = digest
        root = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
        state = root / "fabric-results" / key
        with (
            owner(state),
            Workspace(repo, state / str(task.current_run_id), args.file) as work,
        ):
            if describe(task, work.head)[1] != digest:
                raise RuntimeError("Approved inputs changed")
            check()
            if routed:
                current = subprocess.check_output(
                    ["git", "-C", repo, "rev-parse", "HEAD"], text=True
                ).strip()
                if current != head:
                    raise RuntimeError("Source changed")
                reserve_plan(state.parent, routed, key)
            patch = worker.run(
                work.path,
                goal,
                check,
                lambda line: print(line, flush=True),
                overflow=routed,
                project=repo,
                replay_safe=args.replay_safe,
                operation_key=key,
                journal=lambda submit: submit_once(state, key, submit),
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
            (work.file.parent / "result.patch").write_bytes(patch.encode())
            return (
                f"Review {work.file.parent / 'result.patch'} (workspace sha256 {sha})"
            )

    print(board.run_card(args.card, execute, board=args.fabric_board))
