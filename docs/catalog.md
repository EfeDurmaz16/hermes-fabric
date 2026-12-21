# Hermes plugin catalog draft

Unsubmitted community entry for [Hermes db230ae](https://github.com/NousResearch/hermes-agent/blob/db230aed6d41b1bd3e48133980a7b491474c0bee/plugin-catalog/README.md). This draft describes the exact plugin revision below. Revalidate any new pin.

## Local review installation

Start from a trusted local clone of hermes-fabric with the Hermes Python environment active. Inspect the pinned source before loading it. Validation runs plugin code. Use a fresh profile in a separate shell.

```sh
export HERMES_HOME="$(mktemp -d)"
mkdir "$HERMES_HOME/plugins"
plugin="$HERMES_HOME/plugins/fabric"
git clone . "$plugin"
git -C "$plugin" checkout --detach 776fbc515f2e86da678cea0046ccf2137fcb16b8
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
sha: "776fbc515f2e86da678cea0046ccf2137fcb16b8"
version: "0.1.0"
description: >-
  Run an approved Kanban card through Fabric and return a patch for review.
  Invokes Git and Fabric, updates the board, retains plaintext files locally
  and sends card text and selected files to the configured worker and model.
  Model use and optional Capsule overflow can incur charges.
maintainer: EfeDurmaz16
tier: community
category: tools
docs_url: https://github.com/EfeDurmaz16/hermes-fabric/tree/776fbc515f2e86da678cea0046ccf2137fcb16b8#readme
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
- Review the 43 scanner findings reported by the Hermes v1.0.8 installer for this revision. The noninteractive installation was blocked. No override was used.
- Anonymous clone, validation, CLI discovery, 37 tests and local smoke passed on the [released Hermes setup](install.md). Recheck dependency preparation online before submitting. Catalog CI and maintainer approval are outstanding.

## Installer review at 4be5571

The 42 findings comprise 37 subprocess call sites (including tests and reproduction scripts), four Git clone instructions in documentation and a filename filter in workspace.py. The high severity match is the rule that rejects sensitive filenames such as .env. Keep that filter. Review executable resolution, arguments and working directories for the subprocess calls before trusting any checkout. This inventory does not certify their safety.

Hermes v1.0.8 offered an interactive confirmation after the caution verdict. Declining it stopped installation. Noninteractive installation also stopped. Neither run used an override. Later changes bind Fabric invocations to the absolute path checked at startup. That does not protect against replacing a file at the same path. Repeat the scan before changing the catalog pin.


## Recheck at 776fbc5

The unattended installer blocked this revision with 43 findings. The additional supply chain match is the sentence describing clone instructions in the prior review. The other categories still contain 37 execution matches and one sensitive filename filter. Interactive confirmation was only tested on the earlier revision.

## Runtime review after the path policy change

The candidate checks sensitive path components before reading a Git blob. It retains the old exclusions and covers more private keys and package manager configuration. This also resolves the scanner's environment dump false positive. The Hermes v1.0.8 scanner reported safe for the full working tree and for the staged runtime. The runtime retained 11 medium subprocess findings. Review these calls before installation. A safe verdict is not maintainer approval.

For separate inspection, stage all plugin modules, manifest and license without development files. Run from a trusted checkout with the Hermes environment active.

```sh
review="$(mktemp -d)"
python scripts/package.py "$review/fabric"
HERMES_HOME="$review/home" hermes plugins validate "$review/fabric"
```

This staging step does not change what the repository installer scans. For catalog submission, pin a new immutable commit after verifying the entire repository with the installer. Do not add reviewed findings on behalf of maintainers.
