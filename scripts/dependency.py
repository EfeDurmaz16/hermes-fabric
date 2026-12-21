"""Real local board and daemon with a deterministic model substitute."""

import os
import shutil
import subprocess
import tempfile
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
  if [ -f "__LOG__" ]; then
    [ "$(cat hello.txt)" = updated ] || exit 11
    echo final > hello.txt
    echo child >> "__LOG__"
  else
    [ "$(cat hello.txt)" = hello ] || exit 12
    echo updated > hello.txt
    echo parent >> "__LOG__"
  fi
  echo '{"type":"thread.started","thread_id":"trial"}'
  echo '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1}}'
  ;;
 *) exit 1 ;;
esac
""".replace("__LOG__", str(root / "calls"))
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
        child = kb.create_task(
            conn, title="Finalize hello.txt", assignee="fabric", parents=[card]
        )
        parent_cmd = ["hermes", "fabric", card, "--repo", str(repo)]
        child_cmd = ["hermes", "fabric", child, "--repo", str(repo), "--parent", card]

        def execute(command):
            digest = run(*command).split()[-1]
            print(run(*command, "--approve", digest))
            (patch,) = (home / "fabric-results" / digest).glob("*/result.patch")
            return patch

        assert kb.get_task(conn, child).status == "todo"
        blocked = subprocess.run(
            child_cmd, cwd=repo, capture_output=True, text=True, timeout=40
        )
        assert blocked.returncode and "ready" in blocked.stderr, blocked
        assert not (root / "calls").exists()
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
                first = execute(parent_cmd)
                assert kb.get_task(conn, card).status == "done"
                assert "+updated" in first.read_text()
                assert not run("git", "status", "--short")
                kb.recompute_ready(conn)
                assert kb.get_task(conn, child).status == "ready"
                final = execute(child_cmd)
                assert kb.get_task(conn, child).status == "done"
                assert (root / "calls").read_text().splitlines() == ["parent", "child"]
                assert not run("git", "status", "--short")
                clean = root / "clean"
                run("git", "clone", "-q", "--no-local", str(repo), str(clean))
                assert (clean / "hello.txt").read_text() == "hello\n"
                run("git", "-C", str(clean), "apply", str(final))
                assert (clean / "hello.txt").read_text() == "final\n"
            finally:
                daemon.terminate()
    print("PASS: dependency gate, parent workspace, cumulative patch replay")
