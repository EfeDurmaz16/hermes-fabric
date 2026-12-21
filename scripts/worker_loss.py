"""Kill a paired local runner after a checkpoint. Only the model is simulated."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path


def stop(process):
    if process.poll() is None:
        process.kill()
    process.wait()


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
  pwd -P >> "__ROOT__/calls"
  if mkdir "__ROOT__/first"; then
    echo saved > hello.txt
    echo $$ > "__ROOT__/pid"
    exec "__PYTHON__" -c 'import os,time
while os.path.exists("__ROOT__/pid"): time.sleep(0.1)
raise SystemExit(1)'
  fi
  test "$(cat hello.txt)" = saved || exit 2
  echo updated >> hello.txt
  echo '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1}}'
  ;;
 *) exit 1 ;;
esac
""".replace("__ROOT__", tmp).replace("__PYTHON__", sys.executable)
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
        process = subprocess.Popen(args, cwd=repo, stdout=stdout, env=env)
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
    (root / "worker-home").mkdir()
    remote = dict(
        os.environ, HOME=str(root / "worker-home"), FABRIC_HOME=str(root / "worker")
    )
    daemon, authority = node()
    runner, worker = node(remote)
    run("fabric", "node", "add", worker["node"], worker["listen"])
    run("fabric", "node", "add", authority["node"], env=remote)
    run("fabric", "managed", "drain", authority["node"])
    with connect_closing() as conn:
        card = kb.create_task(conn, title="Update hello.txt", assignee="fabric")
        cmd = ["hermes", "fabric", card, "--repo", str(repo), "--replay-safe"]
        digest = run(*cmd).split()[-1]
        supervisor = launch(*cmd, "--approve", digest)
        receipt = home / "fabric-results" / digest / "submission.json"
        deadline = time.monotonic() + 40
        while True:
            assert supervisor.poll() is None
            if time.monotonic() > deadline:
                raise TimeoutError("No acknowledged cut")
            time.sleep(0.2)
            if not receipt.exists():
                continue
            job = json.loads(receipt.read_bytes())["job"]
            if not (root / "pid").exists():
                continue
            if "checkpoint_acknowledged" in run("fabric", "--json", "audit", "export"):
                break
        before = json.loads(run("fabric", "--json", "managed", "status", job))["job"][
            "attempts"
        ][0]
        assert before["assigned_runner"] == worker["node"]
        inspection = json.loads(
            run("fabric", "--json", "inspect", job, "--attempt", before["attempt"])
        )["inspection"]
        cut = next(
            e["ref"] for e in inspection["evidence"] if e["kind"] == "checkpoint_ack"
        )
        print(inspection["attempts"], flush=True)
        run("fabric", "managed", "drain", authority["node"], "--resume")
        start = time.monotonic()
        stop(runner)
        (root / "pid").unlink()
        assert runner.returncode == -9
        assert daemon.poll() is None and supervisor.poll() is None
        code = supervisor.wait(timeout=90)
        status = json.loads(run("fabric", "--json", "managed", "status", job))
        print(status, flush=True)
        assert code == 0
        old, new = status["job"]["attempts"]
        assert old["status"] == "superseded"
        assert old["attempt"] == before["attempt"]
        assert new["assigned_runner"] == authority["node"]
        assert new["initial_checkpoint"] == cut
        assert new["status"] == "succeeded"
        assert kb.get_task(conn, card).status == "done"
        first, second = (root / "calls").read_text().splitlines()
        assert first != second, (first, second)
        assert not run("git", "status", "--short")
        (patch,) = home.glob("fabric-results/*/*/result.patch")
        run("git", "apply", str(patch))
        assert (repo / "hello.txt").read_text() == "saved\nupdated\n"
        print(f"PASS worker loss to clean replay {time.monotonic() - start:.3f}s")
