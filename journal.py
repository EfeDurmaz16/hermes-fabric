"""Exclusive ownership of a single approved Fabric submission on one host."""

import fcntl
import json
import os
from contextlib import contextmanager


def _sync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def owner(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise PermissionError("Expected a private result directory")
    with (directory / "owner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def submit_once(directory, key, submit):
    """Never guess whether an interrupted remote submission reached Fabric."""
    receipt = directory / "submission.json"
    if receipt.exists():
        state = json.loads(receipt.read_bytes())
        if state["key"] != key or not state["batch"] or not state["job"]:
            raise ValueError("Invalid Fabric submission receipt")
        return state["batch"], state["job"]
    intent = directory / "pending"
    try:
        intent.touch(exist_ok=False)
    except FileExistsError as exc:
        raise RuntimeError(
            "Unknown submission outcome. Inspect Fabric before retrying."
        ) from exc
    _sync(directory)
    result = submit()
    (job,) = result["jobs"]
    batch = result["batch"]
    temp = directory / "receipt.tmp"
    temp.write_text(json.dumps(dict(key=key, batch=batch, job=job)))
    _sync(temp)
    temp.replace(receipt)
    _sync(directory)
    return batch, job


def reserve_plan(root, digest, key):
    """One routed preview may belong to only one card in this profile."""
    directory = root / "plans" / digest
    with owner(directory):
        binding = directory / "binding"
        if binding.exists():
            if binding.read_text() != key:
                raise ValueError("This routed plan belongs to another card")
            return
        with binding.open("x") as out:
            out.write(key)
            out.flush()
            os.fsync(out.fileno())
        _sync(directory)
