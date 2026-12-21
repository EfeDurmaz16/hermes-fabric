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
