"""Stage the complete Hermes runtime for review in a new directory."""

import argparse
import shutil
from pathlib import Path

FILES = (
    "LICENSE",
    "plugin.yaml",
    "__init__.py",
    "automatic.py",
    "pool.py",
    "provider_config.py",
    "board.py",
    "cli.py",
    "discovery.py",
    "journal.py",
    "lineage.py",
    "overflow.py",
    "worker.py",
    "workspace.py",
)


def stage(target):
    root = Path(__file__).resolve().parents[1]
    if {path.name for path in root.glob("*.py")} != set(FILES[2:]):
        raise ValueError("Review the runtime module list before packaging")
    target.mkdir(mode=0o700)
    (target / "cloud").mkdir()
    for name in (*FILES, "cloud/guest.py", "cloud/runtime.mjs", "cloud/provider.mjs"):
        source = root / name
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"Invalid runtime file: {name}")
        shutil.copyfile(source, target / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    stage(parser.parse_args().directory)
