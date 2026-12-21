"""Archive an active Hermes card and verify real Fabric cancellation locally."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path


def stop(process):
    if process.poll() is None:
        process.kill()
    process.wait()


parser = argparse.ArgumentParser()
parser.add_argument("--replace", action="store_true")
replace = parser.parse_args().replace

with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
    stack.callback(time.sleep, 0.5)
    root = Path(tmp)
    home = root / "home"
    repo = root / "repo"
    repo.mkdir()
    plugins = home / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "fabric").symlink_to(Path(__file__).resolve().parents[1])
    (home / "config.yaml").write_text("plugins:\n  enabled: [fabric]\n")
    for command in ["fabric", "hermes"]:
        (root / command).symlink_to(shutil.which(command))
    harness = root / "codex"
    harness.write_text(
        """#!/bin/sh
set -eu
case "$1" in
 --version) echo 'codex-cli 0.155.1' ;;
 login) exit 0 ;;
 exec)
  echo '{"type":"thread.started","thread_id":"trial"}'
  echo partial > hello.txt
  echo $$ >> "__ROOT__/calls"
  for i in $(seq 1 600); do
    if [ -f "__ROOT__/finish" ]; then
      echo '{"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1}}'
      exit 0
    fi
    sleep 0.1
  done
  exit 1
  ;;
 *) exit 1 ;;
esac
""".replace("__ROOT__", tmp)
    )
    harness.chmod(0o700)
    stack.callback(os.environ.update, os.environ.copy())
    stack.callback(os.environ.clear)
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

    def run(*args, env=None):
        return subprocess.check_output(args, cwd=repo, timeout=40, text=True, env=env)

    def launch(*args, env=None, stdout=None):
        process = subprocess.Popen(
            args, cwd=repo, stdout=stdout, env=env, stderr=subprocess.STDOUT
        )
        stack.callback(stop, process)
        return process

    def node(env=None):
        process = launch(
            "fabric",
            "--json",
            "serve",
            "--listen",
            "127.0.0.1:0",
            "--wire",
            "tcp-tls",
            env=env,
            stdout=subprocess.PIPE,
        )
        return process, json.loads(process.stdout.readline())["node"]

    run("git", "init", "-q")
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
    daemon, _ = node()
    with connect_closing() as conn:
        card = kb.create_task(conn, title="Update hello.txt", assignee="fabric")
        cmd = ["hermes", "fabric", card, "--repo", str(repo), "--replay-safe"]
        digest = run(*cmd).split()[-1]
        supervisor = launch(*cmd, "--approve", digest, stdout=subprocess.PIPE)
        receipt = home / "fabric-results" / digest / "submission.json"
        deadline = time.monotonic() + 40
        calls = root / "calls"
        while not (receipt.exists() and calls.exists() and calls.read_text()):
            assert supervisor.poll() is None
            if time.monotonic() >= deadline:
                raise TimeoutError("Worker did not edit fixture")
            time.sleep(0.05)
        submission = json.loads(receipt.read_bytes())

        def state():
            report = run("fabric", "--json", "ps", submission["batch"])
            (outcome,) = json.loads(report)["outcomes"]
            assert outcome["job"] == submission["job"]
            return outcome["state"]

        assert kb.get_task(conn, card).status == "running"
        assert state() == "running"
        if replace:
            # Delay observation until the old job has a genuine successful result.
            supervisor.send_signal(signal.SIGSTOP)
            try:
                old = kb.get_task(conn, card)
                assert kb.reclaim_task(conn, card)
                new = kb.claim_task(conn, card, claimer="replacement")
                assert new and new.current_run_id != old.current_run_id
                assert kb.complete_task(
                    conn,
                    card,
                    result="replacement result",
                    expected_run_id=new.current_run_id,
                )
                (root / "finish").touch()
                while state() != "succeeded":
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Late job state {state()}")
                    time.sleep(0.1)
            finally:
                supervisor.send_signal(signal.SIGCONT)
        else:
            assert kb.archive_task(conn, card)
        output, _ = supervisor.communicate(timeout=20)
        assert b"ClaimLost" in output, output
        assert supervisor.returncode != 0
        deadline = time.monotonic() + 10
        while state() != ("succeeded" if replace else "cancelled"):
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Unexpected Fabric state {state()}")
            time.sleep(0.2)
        task = kb.get_task(conn, card)
        if replace:
            assert task.status == "done" and task.result == "replacement result"
        else:
            assert task.status == "archived" and not task.result
        assert not list(receipt.parent.rglob("result.patch"))
        assert not run("git", "status", "--short")
        assert len(calls.read_text().splitlines()) == 1
        pid = int(calls.read_text())
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("Harness still alive")
            time.sleep(0.1)
        if replace:
            print("PASS: late Fabric success rejected, replacement result intact")
        else:
            print("PASS: archived running card, Fabric cancelled, no result or patch")
