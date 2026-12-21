"""Approved overflow with real Hermes and Fabric, scripted model and loopback actuator."""

import argparse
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


parser = argparse.ArgumentParser()
parser.add_argument("--handoff", choices=["fixture", "live"])
options = parser.parse_args()
pair = options.handoff
if pair and not __debug__:
    raise RuntimeError("Assertions required")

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
    if pair:
        lane = Path(os.environ["LANE"]).resolve()
        if (
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=lane).strip()
            != b"71076b377d7abc25160b9263ec5ae5f3854fd110"
        ):
            raise ValueError("Expected Fabric 71076b3")
        env = {k: os.environ[k] for k in ("HOME", "PATH", "CAPSULE_CORE", "LANE", "PY")}
        if pair == "live":
            for k in (
                "PI_FREE_CONFIRMED",
                "PI_PROVIDER_FILE",
                "HERMES_BUNDLE",
                "CAPSULE_PI_DIR",
            ):
                env[k] = os.environ[k]
        env.update(HERMES_PAIR=pair)
        bridge = subprocess.Popen(
            ["node", Path(__file__).with_name("cloud-turn.mjs").resolve(), tmp],
            cwd=lane,
            env=env,
        )

        def cleanup():
            (root / "abort").touch()
            bridge.wait(timeout=120)

        stack.callback(cleanup)
    harness = root / "codex"
    harness.write_text(
        """#!/bin/sh
set -eu
case "$1" in
 --version) echo 'codex-cli 0.155.1' ;;
 login) exit 0 ;;
 exec)
  if [ "$2" = "--sandbox" ]; then
    cat >/dev/null
    while [ "$#" -gt 1 ]; do
      if [ "$1" = "--output-last-message" ]; then
        echo '{"goals":["Update hello.txt"]}' > "$2"
        exit 0
      fi
      shift
    done
    exit 1
  fi
  echo '{"type":"thread.started","thread_id":"trial"}'
  if [ "$FABRIC_HOME" = "__ROOT__/authority" ]; then
    mkdir "__ROOT__/first"
    echo $$ > "__ROOT__/pid"
    "__PYTHON__" -c 'import os,time
while os.path.exists("__ROOT__/first") and not os.path.exists("__ROOT__/abort") and not os.path.exists("__ROOT__/release"): time.sleep(0.1)'
    echo local > hello.txt
  elif [ -f "__ROOT__/handoff" ]; then
    if [ "$FABRIC_HOME" = "__ROOT__/worker" ]; then phase=a; else phase=b; fi
    cp calc.py "__ROOT__/$phase.tmp"
    mv "__ROOT__/$phase.tmp" "__ROOT__/$phase.in"
    while [ ! -e "__ROOT__/$phase.out" ]; do [ -d "__ROOT__" ] || exit 1; sleep 0.1; done
    cp "__ROOT__/$phase.out" calc.py
    if [ "$phase" = a ]; then
      touch "__ROOT__/edited"
      exec "__PYTHON__" -c 'import os,time
while os.path.isdir("__ROOT__") and not os.path.exists("__ROOT__/abort"): time.sleep(0.1)
raise SystemExit(1)'
    fi
  else
    echo peer > hello.txt
  fi
  echo '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1}}'
  ;;
 *) exit 1 ;;
esac
""".replace("__ROOT__", tmp).replace("__PYTHON__", sys.executable)
    )
    if pair:
        (root / "handoff").touch()
        harness.write_text(
            harness.read_text().replace(
                "Update hello.txt", "Fix add then implement twice using add"
            )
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
    if pair:
        (repo / "calc.py").write_text("def add(a,b):\n    return a-b\n")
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
    daemon, authority = node()

    def pair_node(name):
        directory = root / name
        isolated = root / (name + ".home")
        isolated.mkdir()
        remote = dict(os.environ, HOME=str(isolated), FABRIC_HOME=str(directory))
        process, peer = node(remote)
        if name != "backup":
            run("fabric", "node", "add", peer["node"], peer["listen"])
        run("fabric", "node", "add", authority["node"], env=remote)
        stop(process)
        return peer

    worker = pair_node("worker")
    spare = pair_node("spare")
    if pair:
        backup = pair_node("backup")
    stop(daemon)
    actuator = root / "actuator"
    actuator.write_text("""#!/bin/sh
set -eu
[ "$1" = "$4" ]
export FABRIC_HOME="$2/worker"
export HOME="$FABRIC_HOME.home"
echo "$5" >> "$FABRIC_HOME/requests"
"$2/fabric" serve --listen "$3" --wire tcp-tls </dev/null >"$FABRIC_HOME/daemon.log" 2>&1 &
pid=$!
cat >/dev/null
kill -TERM "$pid"
wait "$pid"
touch "$FABRIC_HOME/stopped"
""")
    if pair:
        actuator.write_text(
            actuator.read_text().replace(
                "cat >/dev/null",
                """echo "$pid" > "$2/runner-pid"
while [ -d "$2" ] && [ ! -f "$2/lost" ] && [ ! -f "$2/abort" ]; do sleep 0.1; done
kill -KILL "$pid"
wait "$pid" || true
[ -f "$2/lost" ] || exit 1
exit 42""",
            )
        )
    actuator.chmod(0o700)
    command = [str(actuator), worker["node"], tmp, worker["listen"]]
    pool = root / "authority/capsule-pool.toml"
    pool.write_text(f"""command = {json.dumps(command)}
ttl_ms = {480000 if pair else 120000}
verified_provider_stop = {str(bool(pair)).lower()}
[routes]
"{worker["node"]}" = "{spare["node"]}"
[overflow]
primaries = ["{worker["node"]}"]
max_active_routes = 1
steady_wait_ms = 500
disk_bytes = 4294967296
""")
    pool.chmod(0o600)
    config = root / "authority" / "authority.toml"
    config.write_text(f'[runner_slots]\n"{authority["node"]}" = 1\n')
    if pair:
        with config.open("a") as out:
            print(f'"{backup["node"]}" = 1', file=out)
    config.chmod(0o600)
    daemon, authority = node()

    def start(title, *options):
        card = kb.create_task(conn, title=title, assignee="fabric")
        cmd = ["hermes", "fabric", card, "--repo", str(repo), *options]
        digest = run(*cmd).split()[-1]
        supervisor = launch(*cmd, "--approve", digest)
        state = home / "fabric-results" / digest
        receipt = state / "submission.json"
        deadline = time.monotonic() + 40
        while not receipt.exists():
            assert supervisor.poll() is None
            if time.monotonic() > deadline:
                raise TimeoutError("Missing submission")
            time.sleep(0.1)
        return supervisor, card, state, json.loads(receipt.read_bytes())["job"]

    def verify(task, expected, content):
        process, card, state, job = task
        if process.wait(timeout=40):
            batch = json.loads((state / "submission.json").read_text())["batch"]
            print(run("fabric", "--json", "diff", batch))
            raise AssertionError("Supervisor failed")
        status = json.loads(run("fabric", "--json", "managed", "status", job))
        (attempt,) = status["job"]["attempts"]
        assert attempt["assigned_runner"] == expected, attempt
        assert attempt["status"] == "succeeded"
        assert kb.get_task(conn, card).status == "done"
        (patch,) = state.glob("*/result.patch")
        assert not run("git", "status", "--short")
        run("git", "apply", str(patch))
        assert (repo / "hello.txt").read_text().strip() == content
        run("git", "apply", "-R", str(patch))
        print(content, job, expected, flush=True)

    with connect_closing() as conn:
        local = start("Write local to hello.txt")
        deadline = time.monotonic() + 30
        while not (root / "pid").exists():
            assert local[0].poll() is None
            if time.monotonic() > deadline:
                raise TimeoutError("Local process did not start")
            time.sleep(0.1)
        slots = run("hermes", "fabric")
        print(slots, flush=True)
        assert "local  reachable  free slots: 0/1" in slots
        scope = repo / ".git/fabric-scope.json"
        name = "calc.py" if pair else "hello.txt"
        scope.write_text(json.dumps({"goals": [[name]]}))
        scope.chmod(0o600)
        title = "Fix add then implement twice using add" if pair else "Update hello.txt"
        plan = json.loads(
            run(
                "fabric",
                "--json",
                "run",
                title,
                "--agents",
                "1",
                "--model",
                "planner-test",
            )
        )
        assert plan["submitted"] is False
        peer = start(
            title,
            "--file",
            name,
            "--fabric-model",
            "planner-test",
            "--overflow",
            worker["node"],
            "--replay-safe",
            "--fabric-plan",
            plan["digest"],
        )
        if pair:
            process, card, state, job = peer
            deadline = time.monotonic() + 300

            def progress():
                if (
                    bridge.poll() is not None
                    or process.poll() is not None
                    or time.monotonic() > deadline
                ):
                    raise RuntimeError("Stopped before verified edit")
                time.sleep(0.2)

            def attempts():
                return json.loads(run("fabric", "--json", "managed", "status", job))[
                    "job"
                ]["attempts"]

            while not (root / "edited").exists():
                progress()
            remote = dict(
                os.environ,
                HOME=str(root / "backup.home"),
                FABRIC_HOME=str(root / "backup"),
            )
            launch(
                "fabric",
                "serve",
                "--listen",
                backup["listen"],
                "--wire",
                "tcp-tls",
                env=remote,
            )
            run("fabric", "node", "add", backup["node"], backup["listen"])
            slots = run("hermes", "fabric")
            print(slots, flush=True)
            assert f"{backup['node']}  reachable  free slots: 1/1" in slots
            print("card", card, "job", job, flush=True)
            first = attempts()[0]
            assert first["assigned_runner"] == worker["node"]

            def cuts():
                report = json.loads(
                    run(
                        "fabric",
                        "--json",
                        "inspect",
                        job,
                        "--attempt",
                        first["attempt"],
                    )
                )
                return [
                    e["ref"]
                    for e in report["inspection"]["evidence"]
                    if e["kind"] == "checkpoint_ack"
                    and e["attempt"] == first["attempt"]
                ]

            count = len(cuts())
            while len(cuts()) <= count:
                progress()
            print("Acknowledged after edit", cuts()[-1], flush=True)
            start_loss = time.monotonic()
            (root / "inject").touch()
            while not (root / "lost").exists():
                progress()
            print("Source gone", flush=True)
            code = process.wait(timeout=180 if pair == "live" else 55)
            print(attempts(), flush=True)
            assert code == 0 and bridge.wait(timeout=30) == 0
            old, new = attempts()
            assert old["status"] == "superseded" and new["status"] == "succeeded"
            assert (
                new["assigned_runner"] == backup["node"]
                and new["initial_checkpoint"] in cuts()[count:]
            )
            assert kb.get_task(conn, card).status == "done"
            (patch,) = state.glob("*/result.patch")
            run("git", "apply", str(patch))
            assert (
                (repo / "calc.py").read_text()
                == "def add(a,b):\n    return a+b\ndef twice(x):\n    return add(x,x)\n"
            )
            run("git", "apply", "-R", str(patch))
            print(
                "PASS loss request to replay", time.monotonic() - start_loss, flush=True
            )
        else:
            verify(peer, worker["node"], "peer")
        assert (root / "worker/requests").read_text().splitlines() == [peer[3]]
        if not pair:
            assert (root / "worker/stopped").exists()
        assert local[0].poll() is None
        os.kill(int((root / "pid").read_text()), 0)
        (root / "release").touch()
        verify(local, authority["node"], "local")
        print("PASS peer finished while local slot occupied")
