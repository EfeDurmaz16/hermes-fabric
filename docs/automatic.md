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
