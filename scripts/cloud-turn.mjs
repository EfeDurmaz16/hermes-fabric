import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";

import { readFile, writeFile, mkdtemp, rm } from "node:fs/promises";
import { execFile, spawnSync } from "node:child_process";
import { promisify } from "node:util";
import { existsSync } from "node:fs";
import { rename } from "node:fs/promises";
import { isAbsolute, join } from "node:path";
import { pathToFileURL } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

const root = process.argv[2];
assert(isAbsolute(root) && process.cwd() === process.env.LANE);
const { open } = await import(
  pathToFileURL(join(process.env.LANE, "cloud.mjs"))
);
const mode = process.env.HERMES_PAIR;
assert(["fixture", "live"].includes(mode));
const fixture = mode === "fixture";
const live = process.env.HERMES_PAIR === "live";
const core = await import(process.env.CAPSULE_CORE);
const hash = (b) => createHash("sha256").update(b).digest("hex");
const sid = randomUUID(),
  proof = randomBytes(8).toString("hex");

const start = performance.now();
const ms = () => Math.round(performance.now() - start);
const log = (event) => console.log(JSON.stringify(event));
function check() {
  if (existsSync(join(root, "abort")) || ms() > 480000)
    throw Error("Cancelled or expired");
}
async function wait(name) {
  while (!existsSync(join(root, name))) {
    check();
    await delay(100);
  }
  check();
  return readFile(join(root, name));
}
async function publish(name, data) {
  check();
  const path = join(root, name);
  await writeFile(path + ".tmp", data, { mode: 0o600, flag: "wx" });
  await rename(path + ".tmp", path);
}
async function local() {
  const cwd = await mkdtemp("/tmp/hf-local-");
  return {
    async run(cmd) {
      return (
        await promisify(execFile)("/bin/sh", ["-c", cmd], {
          cwd,
          timeout: 45000,
        })
      ).stdout.trim();
    },
    upload: (name, b) => writeFile(cwd + "/" + name, b),
    download: (name) => readFile(cwd + "/" + name),
    destroy: () => rm(cwd, { recursive: true }),
  };
}
const archive = live ? await readFile(process.env.HERMES_BUNDLE) : null;
async function setup(box) {
  if (live) {
    const size = 8 * 1024 * 1024;
    for (let i = 0; i < archive.length; i += size) {
      check();
      await box.upload(
        "hf-part" + String(i / size).padStart(3, "0"),
        archive.subarray(i, i + size),
      );
    }
    assert.equal(
      await box.run('cat hf-part* | sha256sum | cut -d" " -f1'),
      hash(archive),
    );
    assert.equal(
      await box.run(
        "cat hf-part* | tar xzf - 2>hf-unpack.log && test -x python/bin/python3.14 && echo ok",
      ),
      "ok",
    );
  }
  for (const file of ["guest.py", "bridge.py"])
    await box.upload("hf-" + file, await readFile(file));
  assert.equal(
    await box.run("cp hf-guest.py guest.py && mkdir -p home && echo ok"),
    "ok",
  );
}
const python = live ? "./python/bin/python3.14" : '"' + process.env.PY + '"';
const clean =
  'env -i PATH=/usr/local/bin:/usr/bin:/bin HOME="$PWD/home" PYTHONPATH="$PWD/deps:$PWD/stock" ' +
  python +
  " -B";
const fixed = "def add(a,b):\n    return a+b\n";
async function turn(box, phase) {
  check();
  const command =
    clean +
    " hf-bridge.py " +
    phase +
    " " +
    sid +
    " >hf-output 2>hf-errors; echo $?";
  let done = false;
  const task = box
    .run(command)
    .catch(() => "failed")
    .finally(() => {
      done = true;
    });
  for (let i = 0; i < 90 && !done; i++) {
    if ((await box.run("test -s hf-request && echo yes || echo no")) === "yes")
      break;
    check();
    await delay(250);
  }
  if (!done) {
    const req = await box.download("hf-request");
    assert(req.length <= 262144);
    const { messages } = JSON.parse(req);
    const turns = messages.filter((m) =>
      ["assistant", "user"].includes(m.role),
    );
    assert.deepEqual(
      turns.map((m) => m.role),
      phase === "a" ? ["user"] : ["user", "assistant", "user"],
    );
    assert(JSON.stringify(turns[0]).includes(proof));
    if (phase === "b") assert(!JSON.stringify(turns[2]).includes(proof));
    check();
    const reply = fixture
      ? {
          status: 0,
          stdout: JSON.stringify({
            text:
              phase === "a"
                ? fixed
                : proof + "\ndef twice(x):\n    return add(x,x)",
            input_tokens: 0,
            output_tokens: 0,
          }),
        }
      : spawnSync(process.env.PY, ["relay.py"], {
          input: req,
          timeout: 24000,
          encoding: "utf8",
        });
    assert.equal(reply.status, 0, reply.stderr);
    const { input_tokens, output_tokens } = JSON.parse(reply.stdout);
    log({ phase, input_tokens, output_tokens, ms: ms() });
    await box.upload("hf-response", Buffer.from(reply.stdout));
    await box.run("touch hf-ready");
  }
  const status = await task;
  if (status !== "0")
    throw Error(
      "guest failed " +
        status +
        " " +
        (await box.run("tail -6 hf-errors | cut -c1-155")),
    );
  const record = JSON.parse(await box.run("tail -1 hf-output"));
  assert.equal(record.session, sid);
  assert.equal(record.messages, phase === "a" ? 2 : 4);
  log({ ...record, ms: ms() });
}

async function sandbox(name, run) {
  check();
  const box = live ? await open(name, 10) : await local();
  try {
    check();
    await setup(box);
    check();
    return await run(box);
  } finally {
    await box.destroy();
    log({ name, deleted: true, verified404: live, ms: ms() });
  }
}

const source = await wait("a.in");
assert(source.equals(Buffer.from(fixed.replace("+", "-"))));
const { db, manifest } = await sandbox("e2b", async (box) => {
  await box.upload("hf-nonce", Buffer.from(proof));
  await box.upload("hf-calc.py", source);
  await box.run("mv hf-nonce nonce && mv hf-calc.py calc.py");
  await turn(box, "a");
  await box.run("cp snapshot.db hf-state.db && cp calc.py hf-calc.py");
  const edit = await box.download("hf-calc.py");
  assert(edit.equals(Buffer.from(fixed)));
  const db = await box.download("hf-state.db");
  assert(db.length && db.length < 16000000);
  const manifest = core.createArtifactManifest(
    [
      ["state.db", db],
      ["calc.py", edit],
    ].map(([name, data]) => ({
      name,
      path: name,
      contentType: "application/octet-stream",
      sizeBytes: data.length,
      sha256: hash(data),
    })),
  );
  assert(core.verifyArtifactManifest(manifest).valid);
  log({ checkpoint: manifest.digest.value, ms: ms() });
  await publish("a.out", edit);
  await wait("inject");
  return { db, manifest };
});
const deleted = ms();
await publish("lost", "ok");
const restored = await wait("b.in");
assert(restored.equals(Buffer.from(fixed)));
const output = await sandbox("daytona", async (box) => {
  assert(core.verifyArtifactManifest(manifest).valid);
  for (const { name, sha256 } of manifest.entries) {
    const data = name === "state.db" ? db : restored;
    assert.equal(hash(data), sha256);
    await box.upload("hf-" + name, data);
    assert.equal(hash(await box.download("hf-" + name)), sha256);
  }
  assert.equal(
    await box.run(
      "test ! -e nonce && mv hf-state.db home/state.db && mv hf-calc.py calc.py && echo ok",
    ),
    "ok",
  );
  log({ restoredMs: ms() - deleted });
  await turn(box, "b");
  assert.equal(
    await box.run(
      clean +
        ' -c "from calc import add,twice; assert add(3,2)==5 and twice(21)==42; print(42)"',
    ),
    "42",
  );
  await box.run("cp calc.py hf-calc.py");
  const result = await box.download("hf-calc.py");
  assert(
    result.equals(Buffer.from(fixed + "def twice(x):\n    return add(x,x)\n")),
  );
  return result;
});
await publish("b.out", output);
log({ passed: true, fixture, live, sid, ms: ms() });
