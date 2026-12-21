"""Exercise the installed CLI under local contention with an isolated board."""

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path


def stop(child):
    if child.poll() is None:
        child.kill()
    child.wait()


def verify(text):
    # Compare syntax only. Never import or execute remote source.
    tree = ast.parse(text)
    expected = ast.parse("def add(a,b): return a+b\ndef twice(x): return add(x,x)")
    assert ast.dump(tree) == ast.dump(expected), "Unexpected patch syntax"


parser = argparse.ArgumentParser()
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--live", action="store_true")
mode.add_argument("--normal", action="store_true")
args = parser.parse_args()
if not __debug__:
    raise SystemExit("Assertions required")
test = "live-loss" if args.live else "fixture-normal" if args.normal else "fixture-loss"

with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
    root = Path(tmp)
    home = root / "home"
    repo = root / "repo"
    repo.mkdir()
    plugins = home / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "fabric").symlink_to(Path(__file__).resolve().parents[1])
    (home / "config.yaml").write_text("plugins:\n  enabled: [fabric]\n")
    sources = {
        key: os.environ[key]
        for key in (
            "LANE",
            "PY",
            "CAPSULE_CORE",
            "CAPSULE_PI_DIR",
            "HERMES_BUNDLE",
            "PI_PROVIDER_FILE",
        )
    }
    real_home = os.environ["HOME"]
    node_path = str(Path(shutil.which("node")).resolve().parent)
    for command in ("fabric", "hermes", "node"):
        (root / command).symlink_to(shutil.which(command))
    harness = root / "codex"
    harness.write_text(
        """#!/bin/sh
set -eu
case "$1" in
 --version) echo 'codex-cli 0.155.1' ;;
 login) exit 0 ;;
 exec)
  echo '{"type":"thread.started","thread_id":"blocker"}'
  mkdir "__ROOT__/busy"
  while [ -d "__ROOT__" ] && [ ! -f "__ROOT__/release" ]; do sleep 0.1; done
  echo local > hello.txt
  echo '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1}}'
  ;;
 *) exit 1 ;;
esac
""".replace("__ROOT__", tmp)
    )
    harness.chmod(0o700)
    os.environ.clear()
    os.environ.update(
        HERMES_DISABLE_LAZY_INSTALLS="1",
        UV_OFFLINE="1",
        PATH=f"{tmp}:/usr/bin:/bin",
        HOME=str(home),
        HERMES_HOME=str(home),
        FABRIC_HOME=str(root / "authority"),
    )
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect_closing

    def run(*command, env=None):
        return subprocess.check_output(
            command, cwd=repo, timeout=45, text=True, env=env
        )

    def node():
        daemon = subprocess.Popen(
            [
                "fabric",
                "--json",
                "serve",
                "--listen",
                "127.0.0.1:0",
                "--wire",
                "tcp-tls",
            ],
            cwd=repo,
            stdout=subprocess.PIPE,
        )
        stack.callback(stop, daemon)
        return daemon, json.loads(daemon.stdout.readline())["node"]["node"]

    run("git", "init", "-q")
    original = "def add(a,b):\n    return a-b\n"
    (repo / "calc.py").write_text(original)
    (repo / "hello.txt").write_text("hello\n")
    run("git", "add", ".")
    run(
        "git",
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-qm",
        "init",
    )
    daemon, node_id = node()
    stop(daemon)
    config = root / "authority/authority.toml"
    config.write_text(f'[runner_slots]\n"{node_id}" = 1\n')
    config.chmod(0o600)
    daemon, _ = node()
    print(
        run("hermes", "fabric", "--connect-providers", env=dict(os.environ, **sources)),
        flush=True,
    )

    def preview(card, name, *extra, env=None):
        cmd = ["hermes", "fabric", card, "--repo", str(repo), "--file", name, *extra]
        result = run(*cmd, env=env)
        print(result, flush=True)
        key = result.split()[-1]
        assert re.fullmatch("[0-9a-f]{64}", key)
        return [*cmd, "--approve", key], key

    with connect_closing() as conn:
        local = kb.create_task(
            conn, title="Write local to hello.txt", assignee="fabric"
        )
        command, _ = preview(local, "hello.txt")
        holder = subprocess.Popen(command, cwd=repo)
        stack.callback(stop, holder)
        stack.callback((root / "release").touch)
        deadline = time.monotonic() + 40
        while not (root / "busy").exists():
            if holder.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Local slot not occupied")
            time.sleep(0.1)
        slots = run("hermes", "fabric")
        print(slots, flush=True)
        assert "local  reachable  free slots: 0/1" in slots
        card = kb.create_task(
            conn,
            title="Fix add to return a+b then implement twice using add. Return exactly two functions def add(a,b): return a+b and def twice(x): return add(x,x), no other statements.",
            assignee="fabric",
        )
        env = dict(
            os.environ,
            HERMES_FABRIC_TEST=test,
            PATH=os.environ["PATH"] + ":" + node_path,
        )
        if args.live:
            env.update(
                CODEX_HOME=str(Path(real_home) / ".codex"), PI_FREE_CONFIRMED="yes"
            )
        command, key = preview(card, "calc.py", "--auto", env=env)
        subprocess.run(command, cwd=repo, check=True, timeout=700, env=env)
        assert holder.poll() is None
        assert kb.get_task(conn, card).status == "done"
        (patch,) = (home / "fabric-results" / key).glob("*/result.patch")
        assert not run("git", "status", "--short")
        run("git", "apply", str(patch))
        text = (repo / "calc.py").read_text()
        if args.live:
            verify(text)
        else:
            assert text == original + "# final\n", repr(text)
        run("git", "apply", "-R", str(patch))
        (root / "release").touch()
        assert holder.wait(timeout=30) == 0
        assert kb.get_task(conn, local).status == "done"
        print("PASS", test, card, "patch verified while local slot occupied")
