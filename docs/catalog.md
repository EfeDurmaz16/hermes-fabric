# Hermes plugin catalog draft

Unsubmitted community entry for [Hermes db230ae](https://github.com/NousResearch/hermes-agent/blob/db230aed6d41b1bd3e48133980a7b491474c0bee/plugin-catalog/README.md). This draft describes the exact plugin revision below. Revalidate any new pin.

## Local review installation

Use a clean profile and review the pinned source first. Hermes labels this a custom source until the catalog maintainers approve it.

```sh
export HERMES_HOME="$(mktemp -d)"
hermes plugins install EfeDurmaz16/hermes-fabric --ref 2e90f38244eaa3936c10bf917c3e89541faf2acd
hermes plugins enable fabric
hermes fabric --help
```

Hermes v1.0.8 installed this revision without interactive input or scanner overrides. Enable, CLI discovery, validation and the installed smoke test passed. Scanning the installed tree returned safe with 45 medium findings and no high findings. This does not certify the plugin.

## Proposed plugin-catalog/fabric.yaml

```yaml
name: fabric
title: Hermes Fabric
repo: https://github.com/EfeDurmaz16/hermes-fabric
sha: "2e90f38244eaa3936c10bf917c3e89541faf2acd"
version: "0.1.0"
description: >-
  Run an approved Kanban card through Fabric and return a patch for review.
  Invokes Git and Fabric, updates the board, retains plaintext files locally
  and sends card text and selected files to the configured worker and model.
  Model use and optional Capsule overflow can incur charges.
maintainer: EfeDurmaz16
tier: community
category: tools
docs_url: https://github.com/EfeDurmaz16/hermes-fabric/tree/2e90f38244eaa3936c10bf917c3e89541faf2acd#readme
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
- Review the remaining medium findings and the external process trust boundary. The local suite passed 39 tests. Catalog CI and maintainer approval remain outstanding.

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
