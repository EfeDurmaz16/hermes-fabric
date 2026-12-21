"""Private, path-only configuration for the pinned provider bridge."""

import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path

_FIELDS = (
    "LANE",
    "PY",
    "CAPSULE_CORE",
    "CAPSULE_PI_DIR",
    "HERMES_BUNDLE",
    "PI_PROVIDER_FILE",
)
_FILE = "fabric-providers.json"


def _private(path):
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as stream:
        info = os.fstat(stream.fileno())
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_nlink == 1
        ):
            raise PermissionError("Expected an owned, private 0600 file")
        data = stream.read(16385)
        if len(data) > 16384:
            raise ValueError("Provider file too large")
        return data


def _pin(root, expected):
    rev = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        timeout=5,
        env={"PATH": os.environ["PATH"]},
    )
    if rev.strip() != expected:
        raise ValueError("Provider dependency revision changed")


def _validate(values):
    if not isinstance(values, dict) or set(values) != set(_FIELDS):
        raise ValueError("Invalid provider profile")
    paths = {}
    for key in _FIELDS:
        value = values.get(key)
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError(f"Set {key} to an absolute path")
        # Retain the venv interpreter and reject final credential symlinks.
        path = Path(value)
        paths[key] = path.parent.resolve(strict=True) / path.name
        if key in ("LANE", "CAPSULE_PI_DIR"):
            if not path.is_dir():
                raise ValueError(f"Missing {key} directory")
        elif not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing {key} file")
    lane = paths["LANE"].resolve()
    paths["LANE"] = lane
    if lane.parts[-2:] != ("examples", "hermes") or not all(
        (lane / name).is_file() for name in ("relay.py", "cloud.mjs", "bridge.py")
    ):
        raise ValueError("Expected Fabric examples/hermes")
    _pin(lane, b"71076b377d7abc25160b9263ec5ae5f3854fd110")
    py = paths["PY"]
    if not os.access(py, os.X_OK) or not (py.parent.parent / "pyvenv.cfg").is_file():
        raise ValueError("Expected the Hermes virtual environment interpreter")
    _pin(py.parent, b"db230aed6d41b1bd3e48133980a7b491474c0bee")
    core = paths["CAPSULE_CORE"]
    if (
        core.parts[-4:] != ("packages", "core", "dist", "index.js")
        or paths["CAPSULE_PI_DIR"] != core.parents[3] / "node_modules/.pnpm"
    ):
        raise ValueError("Expected the Capsule build and matching dependencies")
    _pin(core.parent, b"8e823ef0c0563224eb2f03cc8b373582d8e3971f")
    with paths["HERMES_BUNDLE"].open("rb") as archive:
        if archive.read(2) != b"\x1f\x8b":
            raise ValueError("Expected a gzip runtime bundle")
    lines = _private(paths["PI_PROVIDER_FILE"]).splitlines()
    for prefix in (b"E2B_API_KEY=", b"DAYTONA_API_KEY="):
        matches = [
            line[len(prefix) :].strip() for line in lines if line.startswith(prefix)
        ]
        if len(matches) != 1 or not re.fullmatch(
            rb"[a-zA-Z0-9_.=+/-]{1,1024}", matches[0]
        ):
            raise ValueError("Expected exactly one valid key per provider")
    return {k: str(v) for k, v in paths.items()}


def save(home: Path) -> dict[str, str]:
    values = _validate({k: os.environ.get(k) for k in _FIELDS})
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=home, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(json.dumps(values).encode())
            stream.flush()
            os.fsync(stream.fileno())
            temp.replace(home / _FILE)
        finally:
            temp.unlink(missing_ok=True)
    return values


def load(home: Path) -> dict[str, str]:
    return _validate(json.loads(_private(home / _FILE)))
