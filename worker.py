"""Single direct Fabric batch for trusted, committed text fixtures."""

import difflib
import json
import os
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path


def _call(root, *args):
    binary = os.environ.get("FABRIC_BIN", "fabric")
    if "/" in binary:
        binary = str(Path(binary).resolve())
    result = subprocess.run(
        [binary, "--json", "--non-interactive", *args],
        cwd=root,
        capture_output=True,
        timeout=60,
    )
    if result.returncode:
        raise RuntimeError(f"Fabric {args[0]} exited {result.returncode}")
    return json.loads(result.stdout)


def discover():
    return _call(None, "doctor")


def _patch(root, report, job):
    (row,) = report["alternatives"]
    if row["job"] != job or not row["input"]:
        raise ValueError("unverified Fabric output")
    patch = []
    for change in row["changes"]:
        name = change["path"]
        edit = change["edit"]
        if (
            not re.fullmatch(r"[a-zA-Z0-9_./-]+", name)
            or any(p in ("", ".", "..", ".git") for p in name.split("/"))
            or not edit
            or not change["before"]
            or not change["after"]
            or any(change[k]["kind"] != "file" for k in ("before", "after"))
            or change["before"]["mode"] != change["after"]["mode"]
        ):
            raise ValueError("expected a bounded regular text edit")
        original = subprocess.check_output(
            ["git", "show", f"HEAD:{name}"], cwd=root
        ).decode()
        start = edit["line"] - 1
        lines = original.splitlines(keepends=True)
        offset = len("".join(lines[:start]))
        if not 0 <= start <= len(lines) or not original.startswith(
            edit["removed"], offset
        ):
            raise ValueError("base mismatch")
        updated = (
            original[:offset]
            + edit["added"]
            + original[offset + len(edit["removed"]) :]
        )
        for line in difflib.unified_diff(
            lines, updated.splitlines(keepends=True), "a/" + name, "b/" + name
        ):
            patch.append(
                line
                if line.endswith("\n")
                else line + "\n\\ No newline at end of file\n"
            )
    if not patch:
        raise ValueError("empty Fabric patch")
    return "".join(patch)


def run(
    workspace: Path,
    goal: str,
    check: Callable,
    emit: Callable,
    *,
    overflow=None,
    operation_key=None,
    journal=None,
    project=None,
    timeout=1800,
) -> str:
    """Caller must authorize paid replay before supplying an overflow node."""
    args = ["run", "--goal", goal]
    if operation_key:
        args.extend(["--operation-key", operation_key])
    target = workspace
    if overflow:
        if project is None or not re.fullmatch("[0-9a-f]{64}", overflow):
            raise ValueError("Expected a routed plan bound to a project")
        args = ["run", "--approve", overflow]
        target = project
    check()
    if journal is None:
        submission = _call(target, *args)
        batch = submission["batch"]
        (job,) = submission["jobs"]
    else:
        batch, job = journal(lambda: _call(target, *args))
    previous = None
    deadline = time.monotonic() + timeout
    try:
        while True:
            check()
            if time.monotonic() >= deadline:
                raise TimeoutError("Fabric observation deadline reached")
            (outcome,) = _call(workspace, "ps", batch)["outcomes"]
            state = outcome["state"]
            if outcome["job"] != job:
                raise ValueError("unexpected job")
            activity = (outcome.get("activity") or {}).get("state")
            if activity not in (
                "idle",
                "running",
                "waiting_for_model",
                "generating",
                "executing_tool",
                "waiting_for_permission",
                "waiting_for_input",
                "waiting_for_auth",
                "waiting_for_dependency",
                "requires_action",
            ):
                activity = None
            if (state, activity) != previous:
                emit(f"Fabric {job} {state}" + (f" ({activity})" if activity else ""))
                previous = (state, activity)
            if state in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(1)
    except BaseException as error:
        try:
            _call(workspace, "managed", "cancel", job)
            (final,) = _call(workspace, "ps", batch)["outcomes"]
            if final["job"] != job or final["state"] not in (
                "cancelled",
                "failed",
                "succeeded",
            ):
                error.add_note("Cancellation pending. Inspect the job before retry.")
        except (
            RuntimeError,
            OSError,
            ValueError,
            KeyError,
            subprocess.SubprocessError,
        ):
            error.add_note("Cancellation unconfirmed. Inspect the job before retry.")
        raise
    if state != "succeeded":
        raise RuntimeError(f"Fabric job {state}")
    check()
    patch = _patch(workspace, _call(workspace, "diff", batch), job)
    check()
    return patch
