# Hermes plugin catalog draft

Unsubmitted community entry for [Hermes db230ae](https://github.com/NousResearch/hermes-agent/blob/db230aed6d41b1bd3e48133980a7b491474c0bee/plugin-catalog/README.md). This draft describes the exact plugin revision below. Revalidate any new pin.

## Local review installation

Start from a trusted local clone of hermes-fabric with the Hermes Python environment active. Inspect the pinned source before loading it. Validation runs plugin code. Use a fresh profile in a separate shell.

```sh
export HERMES_HOME="$(mktemp -d)"
mkdir "$HERMES_HOME/plugins"
plugin="$HERMES_HOME/plugins/fabric"
git clone . "$plugin"
git -C "$plugin" checkout --detach a42c8d9b8a5c912af0988c19c3bce707e23a217e
hermes plugins validate "$plugin"
```

After reviewing the warnings, enable the local checkout in this empty profile only.

```sh
printf 'plugins:\n  enabled: [fabric]\n' > "$HERMES_HOME/config.yaml"
hermes fabric --help
```

The CLI displayed card, file, repo, board, approval and overflow options on Python 3.14. This checks discovery only. See the [smoke test](../README.md) for a local job. The noninteractive GitHub installer downloaded the pin but blocked installation on a caution verdict. No scanner override was used. The separate enable command also attempted a managed Python download that failed in the restricted test environment.

## Proposed plugin-catalog/fabric.yaml

```yaml
name: fabric
title: Hermes Fabric
repo: https://github.com/EfeDurmaz16/hermes-fabric
sha: "a42c8d9b8a5c912af0988c19c3bce707e23a217e"
version: "0.1.0"
description: >-
  Run an approved Kanban card through Fabric and return a patch for review.
  Invokes Git and Fabric, updates the board, retains plaintext files locally
  and sends card text and selected files to the configured worker and model.
  Model use and optional Capsule overflow can incur charges.
maintainer: EfeDurmaz16
tier: community
category: tools
docs_url: https://github.com/EfeDurmaz16/hermes-fabric#readme
readme: true
platforms: []
capabilities:
  provides_tools: []
  provides_hooks: []
  provides_middleware: []
  requires_env: []
```

## Proposed PR description

Add the fabric CLI command for trusted Kanban projects. The operator reviews a digest before dispatch. The foreground command claims and updates a card, runs Git and Fabric subprocesses and polls the configured Fabric daemon. It requires a separately configured worker and Codex. Completion means a review patch is available. Project tests remain the operator's responsibility.

The worker and model can receive the card title, body and files from HEAD. Omitting file filters includes the tracked tree. Local results retain plaintext snapshots. Keep credentials and sensitive data out of the inputs. Model use may cost money. Explicit overflow permits paid Capsule execution and replay, which has no live validation at this pin. Cancellation is best effort. Check for external effects before retrying.

## Before submission

- Resolve private Kanban imports with a supported Hermes interface or ask maintainers for a public hook. Local validation warned about kanban_db and connect_closing in board.py, cli.py and scripts/smoke.py.
- Review all 14 installer findings. The high finding at workspace.py line 23 matches a filename rejection pattern. The remaining findings concern the README clone command and subprocess calls. Leave scanner exceptions to maintainers.
- Confirm anonymous clone access, test a released Hermes version before declaring a compatibility floor and rerun `hermes plugins validate /path/to/plugin --install-deps` at the submission pin. Catalog CI and maintainer approval are outstanding.
