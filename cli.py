"""Review and dispatch one explicit Kanban card."""

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from . import board, worker
from .journal import owner, reserve_plan, submit_once
from .lineage import inherit, parent_patch, publish
from .workspace import Workspace


def configure(parser):
    parser.add_argument(
        "--workers",
        action="store_true",
        help="Show active Fabric claims on this board as JSON",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Allow E2B overflow with Daytona recovery for one file",
    )
    parser.add_argument(
        "--connect-providers",
        action="store_true",
        help="Save private provider paths for this profile",
    )
    parser.add_argument("--parent", help="Import a completed direct parent patch")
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

    root = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
    if getattr(args, "workers", False):
        if args.card or args.approve or args.auto or args.connect_providers:
            raise SystemExit("Use --workers separately from dispatch and setup")
        now = int(time.time())
        rows = []
        with connect_closing(kb.kanban_db_path(board=args.fabric_board)) as conn:
            conn.execute("BEGIN")
            for task in kb.list_tasks(conn, assignee="fabric", status="running"):
                if (
                    not (task.claim_lock or "").startswith("fabric:")
                    or task.current_run_id is None
                ):
                    continue
                event = next(
                    (
                        e
                        for e in reversed(kb.list_events(conn, task.id))
                        if e.run_id == task.current_run_id and e.kind == "fabric_worker"
                    ),
                    None,
                )
                data = event.payload if event else {}
                rows.append(
                    dict(
                        card=task.id,
                        title=task.title,
                        run=task.current_run_id,
                        lane="fabric",
                        job=data.get("job"),
                        attempt=data.get("attempt"),
                        runner=data.get("runner"),
                        state=data.get("state", "pending"),
                        lease_valid=(task.claim_expires or 0) > now,
                        supervisor_heartbeat_age_s=max(0, now - task.last_heartbeat_at)
                        if task.last_heartbeat_at
                        else None,
                    )
                )
        print(json.dumps(rows))
        return
    if args.connect_providers:
        from .provider_config import save

        if args.card or args.approve or args.auto:
            raise SystemExit("Connect providers separately from a card")
        save(root)
        print("Saved E2B and Daytona paths. No credentials copied or resources opened.")
        return
    mode = os.environ.get("HERMES_FABRIC_TEST", "")
    if args.auto:
        from .provider_config import load

        if (
            not args.card
            or len(args.file) != 1
            or args.parent
            or args.overflow
            or args.fabric_plan
            or args.fabric_model
        ):
            raise SystemExit(
                "--auto needs one card and one --file without a manual route or parent"
            )
        if mode not in ("", "fixture-loss", "fixture-normal", "live-loss"):
            raise SystemExit("Invalid provider test mode")
        profile = load(root)
    call = worker.preflight()
    if not args.card:
        for item in worker.discover(call):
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

    root = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
    if args.parent and args.overflow:
        raise SystemExit("A saved overflow plan cannot include a parent patch.")

    def read_parent(conn):
        if args.parent not in kb.parent_ids(conn, args.card):
            raise ValueError("Expected a direct dependency")
        parent = kb.get_task(conn, args.parent)
        if not parent or parent.status != "done":
            raise ValueError("Parent is not complete")
        return parent_patch(root, db, args.parent, parent.result, head)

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
        if args.parent:
            payload.extend([args.parent, hashlib.sha256(inherited).hexdigest()])
        if args.auto:
            payload.extend(
                ["auto-v1", profile, mode, "gpt-6.2-sol", os.environ.get("CODEX_HOME")]
            )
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
        inherited = read_parent(conn) if args.parent else None
        goal, digest = describe(card, head)
    if args.overflow:
        from .overflow import preview

        routed = preview(
            call,
            repo,
            goal,
            args.overflow,
            args.fabric_plan,
            args.fabric_model,
            args.file,
        )
        goal, digest = describe(card, head)
    if not args.approve:
        if args.auto:
            print(
                "Allow checkpoint replay, up to one E2B and one Daytona sandbox (10 min each), and two Sol turns via ChatGPT on overflow. Local jobs use your configured Codex."
            )
            print(
                "The card and selected file may leave this machine. Only approve isolated edits.",
                mode,
            )
        if args.replay_safe:
            print(
                "Allows checkpoint and replay. Only approve tasks without external effects."
            )
        if args.parent:
            print(
                "Parent:",
                args.parent,
                "patch SHA256:",
                hashlib.sha256(inherited).hexdigest(),
            )
            print(repr(inherited.decode()))
        print("Files:", repr(args.file or "all tracked files"))
        print(f"{repo} @ {head}\n{goal!r}")
        if args.overflow:
            print(f"Capsule overflow: {args.overflow!r}")
        if routed:
            print(
                f"Model: {args.fabric_model!r}. Routed plan: {routed}. Approving allows paid overflow and checkpoint replay."
            )
        print("Review all tracked files and worker permissions. Codex may incur costs.")
        print(f"Repeat with --approve {digest}")
        return
    if args.approve != digest:
        raise SystemExit("Preview changed. Review again.")

    def execute(task, verify_claim):
        def check():
            verify_claim()
            if args.parent:
                with connect_closing(db) as reader:
                    if read_parent(reader) != inherited:
                        raise RuntimeError("Parent changed during execution")

        check.report = getattr(verify_claim, "report", None)
        key = digest

        state = root / "fabric-results" / key
        with (
            owner(state),
            Workspace(repo, state / str(task.current_run_id), args.file) as work,
        ):
            if describe(task, work.head)[1] != digest:
                raise RuntimeError("Approved inputs changed")
            check()
            if inherited:
                base = inherit(work, inherited)
            if routed:
                current = subprocess.check_output(
                    ["git", "-C", repo, "rev-parse", "HEAD"], text=True
                ).strip()
                if current != head:
                    raise RuntimeError("Source changed")
                reserve_plan(state.parent, routed, key)
            if args.auto:
                from .automatic import run as auto_run

                patch = auto_run(
                    call,
                    work.path,
                    goal,
                    check,
                    lambda line: print(line, flush=True),
                    profile=profile,
                    path=args.file[0],
                    state=state,
                    key=key,
                    journal=lambda submit: submit_once(state, key, submit),
                    mode=mode,
                )
            else:
                patch = worker.run(
                    call,
                    work.path,
                    goal,
                    check,
                    lambda line: print(line, flush=True),
                    report_assignment=check.report,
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
            data = patch.encode()
            if inherited:
                data = subprocess.check_output(
                    ["git", "diff", "--no-ext-diff", "--no-textconv", "--cached", base],
                    cwd=work.path,
                )
                if not data:
                    raise ValueError("Combined patch is empty")
            check()
            (work.file.parent / "result.patch").write_bytes(data)
            publish(work.file.parent, db, task.id, head, data, sha)
            return (
                f"Review {work.file.parent / 'result.patch'} (workspace sha256 {sha})"
            )

    print(board.run_card(args.card, execute, board=args.fabric_board))
