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
) -> str:
    """Caller must authorize paid replay before supplying an overflow node."""
    args = ["run", "--goal", goal]
    if operation_key:
        args.extend(["--operation-key", operation_key])
    if overflow:
        args.extend(
            ["--capsule-auto", overflow, "--eligible-goal", "1", "--replay-safe"]
        )
    check()
    submission = _call(workspace, *args)
    batch = submission["batch"]
    (job,) = submission["jobs"]
    previous = None
    try:
        while True:
            check()
            (outcome,) = _call(workspace, "ps", batch)["outcomes"]
            state = outcome["state"]
            if outcome["job"] != job:
                raise ValueError("unexpected job")
            if state != previous:
                emit(f"Fabric {job} {state}")
                previous = state
            if state in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(1)
    except BaseException:
        _call(workspace, "managed", "cancel", job)
        raise
    if state != "succeeded":
        raise RuntimeError(f"Fabric job {state}")
    check()
    patch = _patch(workspace, _call(workspace, "diff", batch), job)
    check()
    return patch
