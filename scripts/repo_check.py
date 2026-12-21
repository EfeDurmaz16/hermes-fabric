"""Compare direct and Kanban dispatch on pinned source, with scripted edits."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("fabric", type=Path)
parser.add_argument("capsule", type=Path)
args = parser.parse_args()
node = shutil.which("node")
if not node:
    raise SystemExit("Requires Node 22.23")
cases = [
    (
        args.fabric,
        "71076b377d7abc25160b9263ec5ae5f3854fd110",
        "sdk/typescript/src/errors.ts",
        "Expose the size limit on FrameTooLargeError",
        "import {FrameTooLargeError as E} from './sdk/typescript/src/errors.ts';"
        "const e=new E(42,40); if(e.cap!==40 || e.length!==42) throw Error('cap');",
    ),
    (
        args.capsule,
        "8e823ef0c0563224eb2f03cc8b373582d8e3971f",
        "packages/core/src/canonical.ts",
        "Encode sparse array holes as null",
        "import {canonicalJson as f} from './packages/core/src/canonical.ts';"
        """if(f([,1])!=='[null,1]' || f({b:1,a:2})!=='{"a":2,"b":1}') throw Error('holes');""",
    ),
]


def command(path, *cmd):
    return subprocess.check_output(cmd, cwd=path, timeout=60)


def verify(path, test, expected):
    result = subprocess.run(
        [node, "--experimental-strip-types", "--input-type=module", "-e", test],
        cwd=path,
        capture_output=True,
        timeout=10,
    )
    if expected:
        result.check_returncode()
    elif not result.returncode or not (
        b"Error: cap" in result.stderr or b"Error: holes" in result.stderr
    ):
        raise AssertionError(result.stderr)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    home = root / "home"
    (home / "plugins").mkdir(parents=True)
    (home / "plugins" / "fabric").symlink_to(Path(__file__).resolve().parents[1])
    (home / "config.yaml").write_text("plugins:\n  enabled: [fabric]\n")
    for name in ("fabric", "hermes"):
        (root / name).symlink_to(shutil.which(name))
    (root / "codex").write_text("""#!/bin/sh
set -eu
case "$1" in
--version) echo 'codex-cli 0.155.1';;
login) exit 0;;
exec)
 echo '{"type":"thread.started","thread_id":"script"}'
 if test -f sdk/typescript/src/errors.ts; then
   file=sdk/typescript/src/errors.ts
   sed -e '/export class FrameTooLargeError extends FrameError {/a\\
  readonly cap: number;
' -e '/this.length = length;/a\\
    this.cap = cap;
' "$file" > temp
 else
   file=packages/core/src/canonical.ts
   sed 's/value.map((item)/Array.from(value, (item)/' "$file" > temp
 fi
 mv temp "$file"
 echo '{"type":"turn.completed","usage":{"input_tokens":0,"cached_input_tokens":0,"output_tokens":0}}';;
*) exit 2;;
esac
""")
    (root / "codex").chmod(0o700)
    os.environ.clear()
    os.environ.update(
        HOME=str(home),
        HERMES_HOME=str(home),
        FABRIC_HOME=str(root / "authority"),
        HERMES_DISABLE_LAZY_INSTALLS="1",
        UV_OFFLINE="1",
        PATH=f"{tmp}:/usr/bin:/bin",
    )
    from hermes_cli import kanban_db as kb
    from hermes_cli.kanban_db_connect import connect_closing

    with (
        subprocess.Popen(
            [
                "fabric",
                "--json",
                "serve",
                "--listen",
                "127.0.0.1:0",
                "--wire",
                "tcp-tls",
            ],
            stdout=subprocess.PIPE,
        ) as daemon,
        connect_closing() as conn,
    ):
        try:
            assert daemon.stdout.readline()
            for index, (source, sha, name, title, test) in enumerate(cases):
                project = root / str(index)
                target = project / name
                target.parent.mkdir(parents=True)
                target.write_bytes(command(source, "git", "show", f"{sha}:{name}"))
                command(project, "git", "init", "-q")
                command(project, "git", "add", ".")
                command(
                    project,
                    "git",
                    "-c",
                    "user.name=Demo",
                    "-c",
                    "user.email=test@example.org",
                    "commit",
                    "-qm",
                    "base",
                )
                verify(project, test, False)
                outputs = []
                for mode in ["direct", "plugin"] if not index else ["plugin", "direct"]:
                    card = kb.create_task(conn, title=title, assignee="fabric")
                    sandbox = project.parent / (mode + str(index))
                    command(
                        root,
                        "git",
                        "clone",
                        "-q",
                        "--local",
                        str(project),
                        str(sandbox),
                    )
                    cmd = [
                        "hermes",
                        "fabric",
                        card,
                        "--repo",
                        str(project),
                        "--file",
                        name,
                    ]
                    if mode == "plugin":
                        digest = command(root, *cmd).decode().split()[-1]
                    start = time.monotonic()
                    if mode == "direct":
                        assert kb.claim_task(conn, card, claimer="direct")
                        command(sandbox, "codex", "exec", title)
                        patch = command(sandbox, "git", "diff")
                        command(sandbox, "git", "restore", name)
                        run = kb.get_task(conn, card).current_run_id
                        assert kb.complete_task(
                            conn, card, result="review", expected_run_id=run
                        )
                    else:
                        command(root, *cmd, "--approve", digest)
                        (path,) = (home / "fabric-results" / digest).glob(
                            "*/result.patch"
                        )
                        patch = path.read_bytes()
                    assert kb.get_task(conn, card).status == "done"
                    subprocess.run(
                        ["git", "apply", "-"], input=patch, cwd=sandbox, check=True
                    )
                    verify(sandbox, test, True)
                    outputs.append((sandbox / name).read_bytes())
                    print(
                        json.dumps(
                            dict(
                                path=name,
                                mode=mode,
                                elapsed_ms=round(1000 * (time.monotonic() - start), 1),
                            )
                        ),
                        flush=True,
                    )
                assert outputs[0] == outputs[1]
                assert not command(project, "git", "status", "--short")
        finally:
            daemon.terminate()
