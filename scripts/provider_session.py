"""Run the pinned Fabric two-turn session under a real plugin claim."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import board  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fabric", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    lane = args.fabric.resolve() / "examples/hermes"
    if (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=lane).strip()
        != b"71076b377d7abc25160b9263ec5ae5f3854fd110"
    ):
        raise SystemExit("Use Fabric 71076b3")
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(
            HERMES_HOME=home,
            HERMES_KANBAN_DB=home + "/board.db",
            HERMES_DISABLE_LAZY_INSTALLS="1",
        )
        from hermes_cli import kanban_db as kb
        from hermes_cli.kanban_db_connect import connect_closing

        with connect_closing() as db:
            card = kb.create_task(
                db, title="Fix add then implement twice using add", assignee="fabric"
            )

        def execute(task, check):
            check()
            env = {
                key: os.environ[key]
                for key in ("PATH", "HOME", "HERMES_HOME", "CAPSULE_CORE")
            }
            if args.live:
                for key in (
                    "PI_FREE_CONFIRMED",
                    "PI_PROVIDER_FILE",
                    "HERMES_BUNDLE",
                    "CAPSULE_PI_DIR",
                ):
                    env[key] = os.environ[key]
            env.update(
                PY=sys.executable, HERMES_PAIR="live" if args.live else "fixture"
            )
            events = []
            run = str(task.current_run_id)
            with subprocess.Popen(
                ["node" if args.live else "bun", "session.mjs", card, run],
                cwd=lane,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            ) as child:
                for line in child.stdout:
                    event = json.loads(line)
                    check()
                    if "grant" in event:
                        print("ok", file=child.stdin, flush=True)
                    else:
                        events.append(event)
                        print(json.dumps(event), flush=True)
                if child.wait():
                    raise RuntimeError("Session failed")
            final = events[-1]
            turns = [(e["session"], e["messages"]) for e in events if "messages" in e]
            deleted = [
                e["name"]
                for e in events
                if e.get("deleted") and e.get("verified404") == args.live
            ]
            if not (
                final.get("passed")
                and final["live"] == args.live
                and (final["card"], final["run"]) == (card, run)
                and turns == [(final["sid"], 2), (final["sid"], 4)]
                and deleted == ["e2b", "daytona"]
            ):
                raise RuntimeError("Incomplete session evidence")
            return "Verified add and twice in session " + final["sid"]

        result = board.run_card(card, execute)
        with connect_closing() as db:
            task = kb.get_task(db, card)
            if task.status != "done" or task.result != result:
                raise RuntimeError("Card completion mismatch")
            print(json.dumps(dict(card=card, status=task.status)))


if __name__ == "__main__":
    main()
