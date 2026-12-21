import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";

import { readFile, writeFile, mkdtemp, rm } from "node:fs/promises";
import { execFile, spawnSync } from "node:child_process";
import { promisify } from "node:util";
import { existsSync } from "node:fs";
import { rename } from "node:fs/promises";
import { isAbsolute, join } from "node:path";

import { setTimeout as delay } from "node:timers/promises";

const root = process.argv[2];
assert(isAbsolute(root) && process.cwd() === process.env.LANE);
import { open } from "./provider.mjs";
const mode = process.env.HERMES_PAIR;
assert(["fixture", "live"].includes(mode));
const fixture = mode === "fixture";
const live = process.env.HERMES_PAIR === "live";
const core = await import(process.env.CAPSULE_CORE);
const hash = (b) => createHash("sha256").update(b).digest("hex");
const sid = randomUUID(),
  proof = randomBytes(8).toString("hex");

let draftHash;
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
    absent: async () => !existsSync(cwd),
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
    await box.upload(
      "hf-" + file,
      await readFile(
        file === "guest.py" ? new URL("./guest.py", import.meta.url) : file,
      ),
    );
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
const { goal, path, content } = JSON.parse(await wait("request.json"));
assert(typeof goal === "string" && goal.trim() && goal.length <= 2048);
assert(typeof path === "string" && path.length <= 512);
assert(
  typeof content === "string" &&
    Buffer.byteLength(content) <= 8192 &&
    !content.includes("\0"),
);
let calls = 0;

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
    if (phase === "b") {
      assert(!JSON.stringify(turns[2]).includes(proof));
      const draft = turns[1].content;
      assert(typeof draft === "string" && hash(draft.trim()) === draftHash);
      log({ historyVerified: true, ms: ms() });
    }
    check();
    assert(++calls === (phase === "a" ? 1 : 2));
    const reply = fixture
      ? {
          status: 0,
          stdout: JSON.stringify({
            text:
              phase === "a"
                ? content + "# draft\n"
                : content + "# final\n",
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
    const { input_tokens, output_tokens, text } = JSON.parse(reply.stdout);
    if (phase === "a") draftHash = hash(text.trim());
    log({ phase, input_tokens, output_tokens, ms: ms() });
    await box.upload("hf-response", Buffer.from(reply.stdout));
    await box.run("touch hf-ready");
  }
  const status = await task;
  if (status !== "0") {
    const errors = (await box.download("hf-errors")).toString();
    const line = [...errors.matchAll(/guest\.py", line (\d+)/g)].at(-1)?.[1];
    throw Error("Guest validation failed at line " + (line ?? "unknown"));
  }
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
    if (!box.gone) await box.destroy();
    log({ name, deleted: true, verified404: live, ms: ms() });
  }
}

const source = await wait("a.in");
assert(source.equals(Buffer.from(content)));
async function finish(box) {
  await turn(box, "b");
  const result = await box.download("hf-source");
  assert(result.length && result.length <= 8192 && !result.includes(0));
  new TextDecoder("utf8", { fatal: true }).decode(result);
  return result;
}
const state = await sandbox("e2b", async (box) => {
  await box.upload("hf-card", Buffer.from(JSON.stringify({ goal, path })));
  await box.upload("hf-nonce", Buffer.from(proof));
  await box.upload("hf-source", source);
  await turn(box, "a");
  await box.run("cp snapshot.db hf-state.db");
  const edit = await box.download("hf-source");
  assert(edit.length && edit.length <= 8192 && !edit.includes(0));
  new TextDecoder("utf8", { fatal: true }).decode(edit);
  const db = await box.download("hf-state.db");
  assert(db.length && db.length < 16000000);
  const manifest = core.createArtifactManifest(
    [
      ["state.db", db],
      ["source", edit],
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
  await publish("session.db", db);
  await publish("manifest.json", JSON.stringify({ sid, manifest }));
  await publish("a.out", edit);
  while (true) {
    check();
    if (existsSync(join(root, "inject"))) {
      assert.equal(process.env.HERMES_FABRIC_TEST, mode + "-loss");
      await box.destroy();
      box.gone = true;
    }
    if (await box.absent()) {
      box.gone = true;
      return { manifest };
    }
    if (existsSync(join(root, "continue"))) {
      try {
        await box.run("rm -f hf-request hf-ready hf-response");
        return { result: await finish(box) };
      } catch (error) {
        if (calls !== 1 || !(await box.absent())) throw error;
        box.gone = true;
        return { manifest };
      }
    }
    await delay(500);
  }
});
if (state.result) {
  await publish("final", state.result);
} else {
  const deleted = ms();
  await publish("lost", "ok");
  const restored = await wait("b.in");
  const manifest = state.manifest;
  const db = await wait("session.db");
  assert(core.verifyArtifactManifest(manifest).valid);
  const payload = manifest.entries.map(({ name, sha256 }) => {
    const data = name === "state.db" ? db : restored;
    assert.equal(hash(data), sha256);
    return { name, data, sha256 };
  });
  const output = await sandbox("daytona", async (box) => {
    for (const { name, data, sha256 } of payload) {
      await box.upload("hf-" + name, data);
      assert.equal(hash(await box.download("hf-" + name)), sha256);
    }
    assert.equal(
      await box.run(
        "test ! -e hf-nonce && mv hf-state.db home/state.db && echo ok",
      ),
      "ok",
    );
    log({ restoredMs: ms() - deleted });
    return finish(box);
  });
  await publish("b.out", output);
}
log({ passed: true, fixture, live, sid, ms: ms() });
