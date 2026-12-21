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
    (root / "codex").write_text("""#!/bin/sh
case "$1" in
 --version) echo 'codex-cli 0.155.1' ;;
 login) exit 0 ;;
 exec)
  echo '{"type":"thread.started","thread_id":"trial"}'
  echo updated > hello.txt
  echo '{"type":"turn.completed","usage":{"input_tokens":1,"cached_input_tokens":0,"output_tokens":1}}'
  ;;
 *) exit 1 ;;
esac
""")
    (root / "codex").chmod(0o700)
    os.environ.clear()
    os.environ.update(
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
                print(run(*cmd, "--approve", preview.split()[-1]))
                assert kb.get_task(conn, card).status == "done"
                assert not run("git", "status", "--short")
                (patch,) = home.glob("fabric-results/*/result.patch")
                run("git", "apply", str(patch))
                assert (repo / "hello.txt").read_text() == "updated\n"
            finally:
                daemon.terminate()
    print("PASS")
