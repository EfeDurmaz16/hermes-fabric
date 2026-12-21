# Hermes Fabric

Run one approved Hermes Kanban card on Fabric and get a patch for review. Early experimental CLI plugin for trusted text projects. Hermes owns the card. Fabric runs a Codex job from its title and body. Your checkout stays untouched.

## Try without a model

Tested with [Hermes db230ae](https://github.com/NousResearch/hermes-agent/tree/db230aed6d41b1bd3e48133980a7b491474c0bee), Python 3.14, Git and [Fabric v0.5.0](https://github.com/EfeDurmaz16/fabric/releases/tag/v0.5.0). Activate the Hermes Python environment and put hermes and fabric on PATH.

```sh
git clone -b codex/hermes-sprint https://github.com/EfeDurmaz16/hermes-fabric
cd hermes-fabric
python scripts/smoke.py
python -m unittest discover -s tests
```

The smoke test uses a temporary profile and a real local daemon. A scripted Codex substitute edits a file. The test checks board completion, a clean source tree and patch replay. No account required.

## Install in a trusted profile

```sh
mkdir -p "${HERMES_HOME:-$HOME/.hermes}/plugins"
ln -s "$PWD" "${HERMES_HOME:-$HOME/.hermes}/plugins/fabric"
```

Add fabric to plugins.enabled in that profile's config.yaml. Keep other plugins intact. Use a dedicated board without competing dispatchers. Prepare a trusted Fabric node with fabric init and configure Codex. Model usage may incur costs.

```sh
hermes fabric --help
hermes fabric
hermes fabric CARD_ID --repo /path/to/project --file src/example.py
```

Replace CARD_ID with a ready card assigned to fabric. Review the card and files. Repeat the final command with --approve followed by the printed digest. Repeat --file for each required file. Omitting it includes the whole tracked tree at HEAD. Only existing regular UTF-8 text edits are supported. Check the patch before applying it with git apply. Done means a patch is ready, not that your project tests passed.

## Boundaries

* Only use trusted repos and prompts. Files and card text can reach the configured worker and model. Screening is a precaution. Never include secrets. Private result folders retain a full plaintext copy of selected files. Remove these when no longer needed.
* The foreground process renews the claim, polls job status and requests cancellation if the claim is lost. Stale runs cannot complete a replacement run. Inspect remote effects before retrying a blocked card. Cancellation is best effort.
* Experimental --overflow NODE authorizes paid Capsule capacity and replay. Use only for replay safe work with a configured Fabric overflow node. This path has not been verified live in this plugin.
* Local checkpoints cover saved text only. Restoring a saved snapshot is tested separately. No automatic mid turn session migration, external side effect replay, continuous log forwarding or stock dispatcher replacement.

[Local setup measurements](docs/comparison.md). MIT license.
