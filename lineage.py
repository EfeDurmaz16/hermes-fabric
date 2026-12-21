"""Import reviewed parent changes only from this profile and this board."""

import hashlib
import json
import re
import subprocess
from pathlib import Path


def publish(directory, db, card, head, patch, snapshot):
    receipt = dict(
        board=str(db),
        card=card,
        head=head,
        snapshot=snapshot,
        patch=hashlib.sha256(patch).hexdigest(),
    )
    (directory / "delivery.json").write_text(json.dumps(receipt))


def parent_patch(root, db, card, result, head):
    match = re.fullmatch(
        r"Review (.+) \(workspace sha256 ([a-f0-9]{64})\)", result or ""
    )
    if not match:
        raise ValueError("Expected a completed Fabric parent")
    path = Path(match[1])
    relative = path.relative_to(root / "fabric-results")
    if (
        not re.fullmatch(r"[0-9a-f]{64}/[0-9]+/result\.patch", relative.as_posix())
        or path.resolve() != root.resolve() / "fabric-results" / relative
    ):
        raise ValueError("Unexpected parent path")
    receipt = path.with_name("delivery.json")
    if receipt.is_symlink():
        raise ValueError("Unsafe receipt")
    patch = path.read_bytes()
    if json.loads(receipt.read_bytes()) != dict(
        board=str(db),
        card=card,
        head=head,
        snapshot=match[2],
        patch=hashlib.sha256(patch).hexdigest(),
    ):
        raise ValueError("Parent delivery changed")
    return patch


def inherit(work, patch):
    base = (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=work.path)
        .strip()
        .decode()
    )
    subprocess.run(
        ["git", "apply", "--index", "-"], cwd=work.path, input=patch, check=True
    )
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Fabric",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--no-gpg-sign",
            "-qm",
            "Import approved parent",
        ],
        cwd=work.path,
        check=True,
    )
    return base
