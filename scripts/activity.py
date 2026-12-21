"""Real local board and daemon with a deterministic model substitute."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    home = root / "home"
    plugins = home / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "fabric").symlink_to(Path(__file__).resolve().parents[1])
    (home / "config.yaml").write_text("plugins:\n  enabled: [fabric]\n")
    for command in ["fabric", "hermes"]:
        (root / command).symlink_to(shutil.which(command))
    (root / "codex").write_text(
        """#!/bin/sh
case "$1" in
 --version) echo 'codex-cli 0.155.1' ;;
 login) exit 0 ;;
 exec)
  echo exec >> "__LOG__"
  echo '{"type":"thread.started","thread_id":"trial"}'
  echo '{"type":"item.started","item":{"type":"command_execution","command":"PRIVATE_TOOL"}}'
  echo '{"type":"item.completed","item":{"type":"agent_message","text":"PRIVATE_MESSAGE"}}'
  for i in $(seq 1 300); do
    if [ -f "__GATE__" ]; then break; fi
    sleep 0.1
  done
  [ -f "__GATE__" ] || exit 71
  echo updated > hello.txt
  echo '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1}}'
  ;;
 *) exit 1 ;;
esac
""".replace("__LOG__", str(root / "calls")).replace("__GATE__", str(root / "release"))
    )
    (root / "codex").chmod(0o700)
    os.environ.clear()
    os.environ.update(
        HERMES_DISABLE_LAZY_INSTALLS="1",
        UV_OFFLINE="1",
        PATH=f"{tmp}:/usr/bin:/bin",
        HOME=str(home),
        HERMES_HOME=str(home),
        FABRIC_HOME=str(root / "fabric-state"),
    )
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect_closing

    repo = root / "repo"
    repo.mkdir()

    def run(*args):
        return subprocess.check_output(args, cwd=repo, timeout=40, text=True)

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
    with connect_closing() as conn:
        card = kb.create_task(conn, title="Update hello.txt", assignee="fabric")
        cmd = ["hermes", "fabric", card, "--repo", str(repo)]
        preview = run(*cmd)
        print(preview)
        with subprocess.Popen(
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
            env=dict(os.environ, FABRIC_ACTIVITY_STREAM="1"),
        ) as daemon:
            try:
                assert daemon.stdout.readline()
                digest = preview.split()[-1]
                receipt = home / "fabric-results" / digest / "submission.json"
                log = root / "stdout"
                gate = root / "release"
                with (
                    log.open("w") as stdout,
                    subprocess.Popen(
                        [*cmd, "--approve", digest], cwd=repo, stdout=stdout
                    ) as supervisor,
                ):
                    try:
                        deadline = time.monotonic() + 20
                        while True:
                            assert supervisor.poll() is None, log.read_text()
                            if time.monotonic() >= deadline:
                                raise TimeoutError(log.read_text())
                            time.sleep(0.1)
                            if not receipt.exists():
                                continue
                            submission = json.loads(receipt.read_bytes())
                            report = run("fabric", "--json", "ps", submission["batch"])
                            (outcome,) = json.loads(report)["outcomes"]
                            assert outcome["job"] == submission["job"]
                            if outcome["state"] != "running":
                                continue
                            detail = run(
                                "fabric", "--json", "managed", "inspect", outcome["job"]
                            )
                            job = json.loads(detail)["job"]["job"]
                            assert job["job"] == submission["job"]
                            (attempt,) = [
                                a
                                for a in job["attempts"]
                                if a["attempt"] == outcome["attempt"]
                                and a["task"] == job["primary_task"]
                            ]
                            marker = attempt.get("first_activity")
                            if marker:
                                print(marker, attempt["attempt"], flush=True)
                                break
                        assert marker["kind"] == "tool_started"
                        elapsed = marker["launch_elapsed_ms"]
                        expected = f"first activity: tool started at {elapsed} ms"
                        while expected not in log.read_text():
                            assert supervisor.poll() is None
                            if time.monotonic() >= deadline:
                                raise TimeoutError(log.read_text())
                            time.sleep(0.05)
                        assert outcome["state"] == "running"
                        assert kb.get_task(conn, card).status == "running"
                        gate.touch()
                        assert supervisor.wait(timeout=20) == 0
                    finally:
                        gate.touch(exist_ok=True)
                        if supervisor.poll() is None:
                            supervisor.kill()
                output = log.read_text()
                print(output)
                assert output.count("first activity") == 1
                assert "PRIVATE_" not in output
                assert (root / "calls").read_text().splitlines() == ["exec"]
                assert kb.get_task(conn, card).status == "done"
                assert not run("git", "status", "--short")
                (patch,) = home.glob("fabric-results/*/*/result.patch")
                run("git", "apply", str(patch))
                assert (repo / "hello.txt").read_text() == "updated\n"
            finally:
                daemon.terminate()
    print("PASS")
