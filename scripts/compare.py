"""Compare local Git inspection with and without workspace provisioning."""

import argparse
import csv
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workspace import Workspace


def inspect_tree(path, files):
    return subprocess.check_output(
        [
            "git",
            "--no-optional-locks",
            "ls-tree",
            "-r",
            "--full-tree",
            "HEAD",
            "--",
            *files,
        ],
        cwd=path,
    )


def elapsed(start):
    return round((perf_counter_ns() - start) / 1_000_000, 3)


def read_direct(repo, files):
    start = perf_counter_ns()
    tree = inspect_tree(repo, files)
    return tree, elapsed(start)


def compare(repo, count, writer, files):
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo, text=True
    ).strip()
    for pair in range(1, count + 1):
        with TemporaryDirectory() as state:
            if pair % 2:
                direct, direct_ms = read_direct(repo, files)
            start = perf_counter_ns()
            ready_ms = inspected_ms = isolated = None
            status = "ok"
            try:
                with Workspace(repo, Path(state), files) as work:
                    ready_ms = elapsed(start)
                    if work.path.resolve() == repo:
                        raise RuntimeError("Expected an isolated workspace")
                    isolated = inspect_tree(work.path, files)
                    inspected_ms = elapsed(start)
            except ValueError as exc:
                if str(exc) != "restricted tracked content":
                    raise
                status = str(exc)
            total_ms = elapsed(start)
            if not pair % 2:
                direct, direct_ms = read_direct(repo, files)
            if isolated is not None and direct != isolated:
                raise RuntimeError("Git trees differ")
            writer.writerow(
                [
                    repo.name,
                    revision,
                    pair,
                    direct.count(b"\n"),
                    direct_ms,
                    ready_ms,
                    inspected_ms,
                    total_ms,
                    status,
                ]
            )
            sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repos", nargs="+", type=Path)
    parser.add_argument("--pairs", type=int, default=5)
    parser.add_argument("--file", action="append", default=[])
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    os.environ["GIT_ALLOW_PROTOCOL"] = "file"
    os.environ["GIT_LFS_SKIP_SMUDGE"] = "1"
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "repo",
            "revision",
            "pair",
            "entries",
            "direct_ms",
            "ready_ms",
            "isolated_inspected_ms",
            "isolated_total_ms",
            "status",
        ]
    )
    for repo in args.repos:
        compare(repo.resolve(), args.pairs, writer, args.file)


if __name__ == "__main__":
    main()
