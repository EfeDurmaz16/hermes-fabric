# Automatic overflow for one Kanban card

Experimental. Use a trusted Unix host with Git, Fabric 0.5, Hermes v1.0.8 and Node 22. The local daemon needs an explicit runner slot limit. The cloud path handles a single tracked UTF8 file up to 8192 bytes and a card goal up to 2048 bytes. Do not submit secrets or tasks with external effects. The remote agent has no shell tools. It drafts and reviews the full file. Your local Codex configuration applies when existing capacity is available.

## Connect once per Hermes profile

Use trusted, immutable local dependencies. The plugin checks checkout revisions but does not authenticate local build outputs. Keep the paths available after setup. Use your existing ChatGPT Codex login and a private 0600 file outside the project with one E2B_API_KEY and DAYTONA_API_KEY assignment each. Never put keys on the command line.

Prepare [Fabric 71076b3](https://github.com/EfeDurmaz16/fabric/tree/71076b377d7abc25160b9263ec5ae5f3854fd110), [Capsule 8e823ef](https://github.com/EfeDurmaz16/capsule/tree/8e823ef0c0563224eb2f03cc8b373582d8e3971f) and [Hermes db230ae](https://github.com/NousResearch/hermes-agent/tree/db230aed6d41b1bd3e48133980a7b491474c0bee) in separate checkouts. Set FABRIC, CAPSULE and HERMES_SRC to their absolute paths. The Hermes checkout below supplies the guest and relay only.

```sh
(cd "$HERMES_SRC" && UV_PROJECT_ENVIRONMENT=.venv314 uv sync --frozen --python 3.14 --no-dev)
(cd "$CAPSULE" && pnpm --filter @capsule-sdk/core --filter @capsule-sdk/e2b --filter @capsule-sdk/daytona install --frozen-lockfile --ignore-scripts && pnpm --filter @capsule-sdk/core build)
bash "$FABRIC/examples/hermes/build-linux.sh" "$HERMES_SRC"
```

Move the resulting clean Linux archive to persistent private storage. Supply the six paths once.

```sh
export LANE="$FABRIC/examples/hermes"
export PY="$HERMES_SRC/.venv314/bin/python"
export CAPSULE_CORE="$CAPSULE/packages/core/dist/index.js"
export CAPSULE_PI_DIR="$CAPSULE/node_modules/.pnpm"
export HERMES_BUNDLE=/absolute/path/to/hermes.tar.gz
export PI_PROVIDER_FILE=/absolute/path/to/providers.env
hermes fabric --connect-providers
```

The profile stores paths only. Connecting validates local configuration and file permissions without contacting providers. Rotate keys in place. Reconnect if paths change.

## Run your own card

Assign a ready card to fabric. Check credits before enabling spending in your shell. Preview and approve the exact card, file and Git revision. Keep the command running until cleanup finishes.

```sh
export PI_FREE_CONFIRMED=yes
hermes fabric "$CARD" --auto --file src/calc.py
hermes fabric "$CARD" --auto --file src/calc.py --approve "$DIGEST"
```

The plugin samples the reachable pool at dispatch. Free or unknown capacity stays on the configured Fabric authority. When all reachable slots are known full, a private Fabric authority runs local proxy processes, leaving the existing daemon untouched. The first proxy sends the selected file and card to a real Hermes guest in E2B. The host relays up to two Sol calls through ChatGPT. A healthy first guest finishes both turns. A confirmed 404 after the first saved edit and before the second model request allows one Daytona replacement. Each sandbox has a ten minute limit. The host verifies the Capsule manifest, restored file and session. A timeout alone does not prove deletion.

The plugin returns a review patch. It never applies the patch to the source checkout. Inspect before applying. A failed cloud reservation blocks resubmission of that approval. Inspect the card and provider inventory before retrying. There is no host crash recovery, global quota across simultaneous cards, silent partition takeover or replay of an ambiguous model request.

## Reproduce the test

With the six setup variables still exported, run from the plugin checkout. The driver creates a temporary board, occupies one local slot, connects a fresh profile and invokes the plugin without those six variables. It checks the returned patch in a disposable checkout.

* `python scripts/automatic.py --normal` uses local guest processes with scripted responses and no loss.
* `python scripts/automatic.py` uses local guest processes and injects loss after the first checkpoint.
* `PI_FREE_CONFIRMED=yes python scripts/automatic.py --live` spends provider credits and two ChatGPT Sol turns. It deletes the source after checkpoint acknowledgement. This tests confirmed loss in a specific window, not loss during an outstanding model request.

The first live pilot recovered the workspace on Daytona in 19.220 seconds after confirmed E2B deletion. The second guest exited during validation after the model replied. No patch was accepted. Both deletions returned verified absence. The pilot did not record which validation failed. The revised bridge checks the original receipt and the first assistant response hash in the second model request instead of requiring the model to repeat a receipt in the file response.

## Live retest

[Selected events](automatic-live.jsonl) from revision 9881dae. One live run passed after the change. The local slot remained occupied. After the first edit was acknowledged, the test deleted E2B. From confirmed absence to verified file and session database restore on Daytona took 19.933 seconds. The second Sol request carried the original receipt and matching assistant response. The same Hermes session grew from two messages to four. Fabric superseded attempt one and completed attempt two on the same job. Both providers returned 404 after cleanup.

The bridge clock reached 88.517 seconds at cleanup. It excludes board setup and final patch checks. The driver verified board completion, applied the patch in a clean disposable checkout, compared the syntax tree of add and twice against the expected implementation and reversed the patch. It did not execute generated code. A single success is not a latency distribution.
