"""Real local board and daemon with a deterministic model substitute."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument(
    "--loss", action="store_true", help="Kill and restart the supervisor"
)
parser.add_argument("--preview-overflow", action="store_true")
options = parser.parse_args()
loss = options.loss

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
  echo exec >> "__LOG__"
  __DELAY__
  echo '{"type":"thread.started","thread_id":"trial"}'
  echo updated > hello.txt
  echo '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1}}'
  ;;
 *) exit 1 ;;
esac
""".replace("__LOG__", str(root / "calls")).replace(
            "__DELAY__", "sleep 3" if loss else ":"
        )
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
        ) as daemon:
            try:
                assert daemon.stdout.readline()
                if options.preview_overflow:
                    scope = repo / ".git/fabric-scope.json"
                    scope.write_text(json.dumps({"goals": [["hello.txt"]]}))
                    scope.chmod(0o600)
                    plan = json.loads(
                        run(
                            "fabric",
                            "--json",
                            "run",
                            "Update hello.txt",
                            "--agents",
                            "1",
                            "--model",
                            "planner-test",
                        )
                    )
                    assert plan["submitted"] is False
                    result = run(
                        *cmd,
                        "--file",
                        "hello.txt",
                        "--fabric-model",
                        "planner-test",
                        "--overflow",
                        "fab1aeaqcaibaeaqcaibaeaqcaibaeaqcaibaeaqcaibaeaqcaibaeaq",
                        "--fabric-plan",
                        plan["digest"],
                    )
                    assert "Routed plan:" in result
                    assert kb.get_task(conn, card).status == "ready"
                    assert not (root / "calls").exists()
                    print("PASS: approved scope preview only")
                    raise SystemExit(0)
                digest = preview.split()[-1]
                approved = [*cmd, "--approve", digest]
                receipt = home / "fabric-results" / digest / "submission.json"
                if not loss:
                    # A direct approval cannot grant checkpoint replay or a new scope.
                    for extra in (["--replay-safe"], ["--file", "hello.txt"]):
                        denied = subprocess.run(
                            [*approved, *extra],
                            cwd=repo,
                            timeout=30,
                            capture_output=True,
                        )
                        assert denied.returncode != 0
                        assert b"Preview changed" in denied.stderr + denied.stdout
                        assert kb.get_task(conn, card).status == "ready"
                        assert not receipt.exists() and not (root / "calls").exists()
                if loss:
                    with subprocess.Popen(approved, cwd=repo) as supervisor:
                        try:
                            deadline = time.monotonic() + 30
                            while not receipt.exists():
                                assert supervisor.poll() is None
                                if time.monotonic() >= deadline:
                                    raise TimeoutError("No submission receipt")
                                time.sleep(0.02)
                            original = json.loads(receipt.read_bytes())
                            for key in ("batch", "job"):
                                assert isinstance(original[key], str) and original[key]
                            assert supervisor.poll() is None
                        finally:
                            supervisor.kill()
                    assert supervisor.returncode == -9
                    assert daemon.poll() is None
                    assert kb.get_task(conn, card).status == "running"
                    conn.execute("UPDATE tasks SET claim_expires=1 WHERE id=?", (card,))
                    conn.commit()
                    kb.release_stale_claims(conn)
                    assert kb.get_task(conn, card).status == "ready"
                    assert run(*cmd).split()[-1] == digest
                output = run(*approved)
                print(output)
                if loss:
                    assert json.loads(receipt.read_bytes()) == original
                    assert f"Fabric {original['job']} succeeded" in output
                assert (root / "calls").read_text().splitlines() == ["exec"]
                assert kb.get_task(conn, card).status == "done"
                assert not run("git", "status", "--short")
                (patch,) = home.glob("fabric-results/*/*/result.patch")
                run("git", "apply", str(patch))
                assert (repo / "hello.txt").read_text() == "updated\n"
            finally:
                daemon.terminate()
    print("PASS")
