"""Explicitly approved, bounded capacity overflow for one text edit."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import pool, worker
from .journal import _sync


def full(rows):
    active = [r for r in rows if r["reachable"]]
    return bool(active) and all(
        r["capacity_known"] and r["available_slots"] == 0 for r in active
    )


def run(
    call, workspace, goal, check, emit, *, profile, path, state, key, journal, mode
):
    check()
    if (state / "cloud-start").exists():
        raise RuntimeError(
            "Cloud submission already reserved. Inspect effects before retry."
        )
    if (
        (state / "pending").exists()
        or (state / "submission.json").exists()
        or not full(worker.discover(call))
    ):
        emit("Using existing Fabric capacity")
        return worker.run(
            call,
            workspace,
            goal,
            check,
            emit,
            report_assignment=getattr(check, "report", None),
            operation_key=key,
            journal=journal,
            replay_safe=True,
        )
    content = (workspace / path).read_bytes().decode()
    if (
        len(content.encode()) > 8192
        or len(goal.encode()) > 2048
        or len(path.encode()) > 512
    ):
        raise ValueError(
            "Automatic mode supports up to 8192 file bytes, 2048 goal bytes and 512 path bytes"
        )
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Install Node 22 for provider execution")
    env = {
        **profile,
        "HOME": str(Path.home()),
        "PATH": os.environ["PATH"],
        "CODEX_HOME": os.environ.get("CODEX_HOME", str(Path.home() / ".codex")),
        "HERMES_FABRIC_TEST": mode,
        "HERMES_PAIR": "fixture" if mode.startswith("fixture") else "live",
        "PI_FREE_CONFIRMED": os.environ.get("PI_FREE_CONFIRMED", ""),
    }
    if env["HERMES_PAIR"] == "live" and env["PI_FREE_CONFIRMED"] != "yes":
        raise RuntimeError("Check provider credits and export PI_FREE_CONFIRMED=yes")
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="hf-") as tmp:
        root = Path(tmp).resolve()
        (root / "request.json").write_text(
            json.dumps(dict(goal=goal, path=path, content=content))
        )
        with pool.proxies(root, call.args[0], path) as (dispatch, replace):
            check()
            (state / "cloud-start").touch(exist_ok=False)
            _sync(state)
            emit("Capacity full. Starting E2B with Daytona reserved for recovery.")
            runtime = Path(__file__).parent / "cloud" / "runtime.mjs"
            child = subprocess.Popen(
                [node, runtime, root], cwd=profile["LANE"], env=env
            )
            first = None
            baseline = None
            ready = False
            replaced = False
            job = None

            def observe(cwd, *args):
                nonlocal first, baseline, ready, replaced, job
                result = dispatch(cwd, *args)
                if args[0] != "ps" or ready:
                    return result
                (row,) = result["outcomes"]
                if row["state"] != "running" or not (root / "edited").exists():
                    return result
                job = row["job"]
                first = row["attempt"]
                record = dispatch(cwd, "inspect", job, "--attempt", first)["inspection"]
                cuts = [
                    e
                    for e in record["evidence"]
                    if e["kind"] == "checkpoint_ack" and e["attempt"] == first
                ]
                if baseline is None:
                    baseline = len(cuts)
                elif len(cuts) > baseline:
                    check()
                    ready = cuts[-1]["ref"]
                    emit(f"Confirmed edit checkpoint {cuts[-1]['ref']}")
                    (
                        root / ("inject" if mode.endswith("-loss") else "continue")
                    ).touch()
                return result

            def guard():
                nonlocal replaced
                check()
                if child.poll() not in (None, 0):
                    raise RuntimeError(
                        "Provider bridge stopped. Inspect cleanup before retry."
                    )
                if ready and (root / "lost").exists() and not replaced:
                    replace()
                    replaced = True
                    emit("E2B no longer exists. Waiting for Fabric recovery.")

            try:
                patch = worker.run(
                    observe,
                    workspace,
                    goal,
                    guard,
                    emit,
                    report_assignment=getattr(check, "report", None),
                    operation_key=key,
                    journal=journal,
                    replay_safe=True,
                    timeout=525,
                )
                if child.wait(timeout=45) != 0 or not ready:
                    raise RuntimeError("Incomplete provider result")
                attempts = dispatch(workspace, "managed", "status", job)["job"][
                    "attempts"
                ]
                if replaced:
                    old, new = attempts
                    if (
                        old["status"] != "superseded"
                        or old["attempt"] != first
                        or new["status"] != "succeeded"
                        or new["initial_checkpoint"] != ready
                        or old["assigned_runner"] == new["assigned_runner"]
                    ):
                        raise RuntimeError("Unexpected attempt lineage")
                elif len(attempts) != 1 or mode.endswith("-loss"):
                    raise RuntimeError("Unexpected execution route")
                emit(json.dumps(dict(job=job, attempts=attempts)))
                return patch
            finally:
                (root / "abort").touch()
                child.wait(timeout=120)
