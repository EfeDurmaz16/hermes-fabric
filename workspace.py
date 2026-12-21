"""Local content checkpoints for trusted synthetic repos and private per-card state."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


def _git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args]).decode()


def _digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


# Deny sensitive names in any path component before reading tracked bytes.
_PRIVATE_MARKERS = (
    ".env",
    "secret",
    "credential",
    ".pem",
    ".key",
    ".sqlite",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".ssh",
    ".aws",
    ".kube",
    ".p12",
    ".pfx",
)


def _check_path(name):
    folded = name.casefold()
    if folded.endswith(".db") or any(marker in folded for marker in _PRIVATE_MARKERS):
        raise ValueError("restricted tracked path")


def _screen(name, data):
    _check_path(name)
    if "\0" in data or re.search(
        r"(?i)(private key|bearer\s|sk-\w+|gh[pousr]_|github_pat_|AKIA[A-Z0-9]{16}"
        r"|(?:api[_-]?key|password|token|secret)[\"']?\s*[:=])",
        data,
    ):
        raise ValueError("restricted tracked content")


class Workspace:
    def __init__(self, repo: Path, state: Path, files=()):
        self.files = set(files)
        self.repo = repo.resolve()
        self.file = state / "checkpoint.json"

    def __enter__(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "work"
        try:
            self.head = _git(self.repo, "rev-parse", "HEAD").strip()
            entries = _git(self.repo, "ls-tree", "-rz", self.head).split("\0")[:-1]
            self.names = []
            self.path.mkdir()
            _git(self.path, "init", "-q")
            for entry in entries:
                meta, name = entry.split("\t", 1)
                if self.files and name not in self.files:
                    continue
                mode, kind, oid = meta.split()
                if (
                    mode not in ("100644", "100755")
                    or kind != "blob"
                    or any(
                        part.lower() in ("", ".", "..", ".git")
                        for part in name.split("/")
                    )
                ):
                    raise ValueError("unsupported tree entry")
                _check_path(name)
                self.names.append(name)
                target = self.path / name
                target.parent.mkdir(parents=True, exist_ok=True)
                data = _git(self.repo, "cat-file", "blob", oid)
                _screen(name, data)
                with target.open("xb") as out:
                    out.write(data.encode())
                target.chmod(int(mode, 8) & 0o777)
            if not self.names or self.files.difference(self.names):
                raise ValueError("select tracked files at HEAD")
            _git(self.path, "add", "-f", ".")
            _git(
                self.path,
                "-c",
                "user.name=Fabric",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "--no-gpg-sign",
                "-qm",
                self.head,
            )
            self._snapshot()
            if self.file.is_symlink():
                raise ValueError("unsafe checkpoint")
            if self.file.exists():
                record = json.loads(self.file.read_bytes())
                payload = record["payload"]
                if (
                    record["sha256"] != _digest(payload)
                    or payload["head"] != self.head
                    or set(payload["files"]) != set(self.names)
                ):
                    raise ValueError("checkpoint mismatch")
                for name in self.names:
                    data = payload["files"][name]
                    _screen(name, data)
                    (self.path / name).write_bytes(data.encode())
                if self._snapshot() != payload:
                    raise ValueError("restore mismatch")
            return self
        except BaseException:
            self.temp.cleanup()
            raise

    def _snapshot(self):
        files = {}
        for name in self.names:
            path = self.path / name
            if (
                path.is_symlink()
                or path.resolve() != self.path.resolve() / name
                or not path.is_file()
                or path.stat().st_nlink != 1
            ):
                raise ValueError("unsafe tracked file")
            files[name] = path.read_bytes().decode()
            _screen(name, files[name])
        return {"head": self.head, "files": files}

    def save(self):
        payload = self._snapshot()
        digest = _digest(payload)
        self.file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=self.file.parent) as staging:
            candidate = Path(staging) / "checkpoint"
            with candidate.open("w") as out:
                json.dump({"sha256": digest, "payload": payload}, out)
                out.flush()
                os.fsync(out.fileno())
            candidate.replace(self.file)
        return digest

    def __exit__(self, *exc):
        self.temp.cleanup()
