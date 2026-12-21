# One replay-safe card with optional Capsule capacity

Experimental Fabric v0.5 path. Use an isolated synthetic Git checkout, the same Fabric authority throughout, an already configured Capsule pool and a specific primary node ID. Planning can incur model charges. Approval permits a paid start and checkpoint replay. Keep secrets and private data out of the entire repo, filenames and prompt. Use only tasks with no external writes.

From the checkout root, set MODEL to your configured Codex model and NODE to the primary's full fab1 ID. This example assumes a tracked src/example.py file. Create the private scope only in a fresh checkout. Stop if a policy already exists.

```sh
(umask 077 && set -C && printf '%s\n' '{"goals":[["src/example.py"]]}' > .git/fabric-scope.json)
```

Generate one local preview if you do not already have one. Review the proposed goal.

```sh
fabric --json run --agents 1 --model "$MODEL" 'Fix the off-by-one error in src/example.py'
```

Set PLAN to the original preview's digest. Set CARD to a ready Kanban card assigned to fabric with its title exactly equal to the returned goals[0] and an empty body. Fabric may rewrite the objective. A mismatch stops dispatch. Keep the same checkout path, HEAD, model, authority and policy.

```sh
hermes fabric "$CARD" --repo "$PWD" --file src/example.py \
  --fabric-plan "$PLAN" --fabric-model "$MODEL" --overflow "$NODE"
```

Review the printed inputs and repeat the Hermes command with `--approve SHA256` using its printed approval hash. Repeat --file for each path in the one goal's scope. Hermes selects the original plan's first goal via Fabric --from-plan and checks the resulting route, scope, model and goal before approving the routed digest. Fabric verifies project and source at approval. The Hermes hash, original plan digest and routed digest are distinct.

Existing capacity is preferred. Overflow is eligible for at most one paid start, with no guarantee a remote worker will run. A routed digest is reserved for one approval in a profile. Different profiles may still reuse the same underlying batch. This is unsuitable for side effects or independent repetitions. The unit tests exercise preview validation with simulated replies, without measuring placement or recovery.

## Local actuator test

Run `python scripts/burst.py` in the test environment. One real job holds the local slot. An approved scoped plan starts a temporary paired daemon through the Fabric Capsule actuator interface. The test verifies the assigned node, one start request, patch replay for both cards and shutdown. It uses a loopback actuator and scripted Codex. It makes no provider request. The initial pilot exposed a diff lookup against the disposable checkout. Routed jobs must read the batch from the project that owns the approved plan.

## Live overflow and executor loss

[Selected events](burst-live.jsonl) from one live trial. Two real Hermes Kanban cards went through the plugin CLI. A scripted job occupied the only local slot. The other card ran two Hermes agent turns with Sol via the local ChatGPT relay. The planner and the Codex command adapter were scripted. The model responses and provider sandboxes were real.

The following is the command shape inside the isolated test. The script prepares the board, trusted peers, one scoped plan, the provider bridge and the failure injector. A normal install alone cannot route arbitrary cards to these providers.

```sh
hermes fabric "$CARD" --repo "$REPO" --file calc.py --fabric-model planner-test \
  --overflow "$PRIMARY" --replay-safe --fabric-plan "$PLAN" --approve "$DIGEST"
```

1. Fabric assigned the approved overflow job to a local proxy runner. Its first workspace request caused the bridge to open E2B. Hermes fixed add there. Capsule verified a manifest covering the session database and source file.
2. A second local proxy registered with one slot after the first edit. No Daytona sandbox existed yet. The injector waited for another acknowledged Fabric checkpoint, then deleted E2B without draining the job.
3. After provider 404 the actuator killed the first proxy and reported a verified stop. Fabric superseded generation one and dispatched generation two with the same job and checkpoint. No manual recover command ran.
4. The second proxy requested execution from the restored file. Only then did the bridge open Daytona. It restored the session database held in host memory, verified both files against the manifest and continued the conversation. Hermes recalled a receipt from the first turn and implemented twice. Both functions passed in Daytona. The final patch replayed locally while the local slot was still occupied. Both providers returned 404 after deletion.

| Interval | Seconds |
| --- | ---: |
| E2B deletion confirmed to verified Daytona restore | 7.746 |
| E2B deletion confirmed to four persisted messages | 20.589 |
| Deletion request to local patch replay | 24.245 |
| Bridge start to final provider cleanup | 89.022 |

This is injected loss with a positive provider stop signal. It does not measure silent failure detection. Fabric daemons stayed on the host. The session backup depends on the live bridge. Fabric permits one automatic paid start. The separately authorized Daytona allocation is controlled by the bridge on the second assignment. The planner, proxy and failure injection are test code. No general provider pool or unattended billing policy ships with the plugin.

The first local rehearsal parked after loss with an unavailable fallback. Registering a reachable standby with explicit capacity before injection fixed the rehearsal. No provider was used for that pilot.

### Repeat

Use the [pinned setup and account requirements](session.md). Activate the Hermes v1.0.8 CLI environment with Fabric 0.5.0 on PATH. Set PY to the absolute Python executable from the separate Hermes db230ae environment. Use Node 22 and the built Capsule SDK even for the fixture. Run from the plugin checkout.

```sh
export LANE="$(cd "$FABRIC/examples/hermes" && pwd -P)"
export CAPSULE_CORE="$CAPSULE/packages/core/dist/index.js"
export CAPSULE_PI_DIR="$CAPSULE/node_modules/.pnpm"
python scripts/burst.py --handoff fixture
```

Only after checking credits and setting PY, HERMES_BUNDLE and PI_PROVIDER_FILE as described above, opt into one sandbox per provider with a ten minute limit each and two Sol calls.

```sh
PI_FREE_CONFIRMED=yes python scripts/burst.py --handoff live
```
