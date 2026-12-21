# Hermes Fabric

Run one approved Hermes Kanban card on Fabric and get a patch for review. Early experimental CLI plugin for trusted text projects. Hermes owns the card. Fabric runs a Codex job from its title and body. Your checkout stays untouched.

[Connect E2B and Daytona once](docs/automatic.md) to try automatic overflow with `hermes fabric "$CARD" --auto --file calc.py`. Preview and approve each card. This experimental path requires a running host, prepared guest bundle and a single tracked text file.

Use [`hermes fabric --workers`](docs/central-board.md) on the board host to see active cards and assigned runners.

## Try without a model

For a new machine, follow the [isolated install guide](docs/install.md) tested with the Hermes v1.0.8 Git tag.

Tested with [Hermes db230ae](https://github.com/NousResearch/hermes-agent/tree/db230aed6d41b1bd3e48133980a7b491474c0bee), Python 3.14, Git and [Fabric v0.5.0](https://github.com/EfeDurmaz16/fabric/releases/tag/v0.5.0). Activate the Hermes Python environment and put hermes and fabric on PATH.

```sh
git clone -b codex/hermes-sprint https://github.com/EfeDurmaz16/hermes-fabric
cd hermes-fabric
python scripts/smoke.py
python scripts/smoke.py --loss
python scripts/smoke.py --preview-overflow
python -m unittest discover -s tests
```

The smoke test uses a temporary profile and a real local daemon. A scripted Codex substitute edits a file. The test checks board completion, a clean source tree and patch replay. No account required.

## Install from GitHub

Use a clean profile and review the pinned source first. Hermes labels this a custom source until the catalog maintainers approve it.

```sh
export HERMES_HOME="$(mktemp -d)"
hermes plugins install EfeDurmaz16/hermes-fabric --ref c0203474d935192c19755f4b9efdc13e29df4426
hermes plugins enable fabric
hermes fabric --help
```

See the [live E2B to Daytona session test](docs/session.md) for the separate supervisor experiment.

If another Fabric is on PATH, set `FABRIC_BIN` to the absolute path of the 0.5.0 executable for the plugin. The standalone scripts use PATH directly. Keep other plugins intact. Use a dedicated board without competing dispatchers. Prepare a trusted Fabric node with fabric init and configure Codex. Model usage may incur costs.

```sh
hermes fabric --help
hermes fabric
hermes fabric CARD_ID --repo /path/to/project --file src/example.py
```

Replace CARD_ID with a ready card assigned to fabric. Review the card and files. Repeat the final command with --approve followed by the printed digest. Repeat --file for each required file. Omitting it includes the whole tracked tree at HEAD. Only existing regular UTF-8 text edits are supported. Check the patch before applying it with git apply. Done means a patch is ready, not that your project tests passed.

## Boundaries

* Only use trusted repos and prompts. Files and card text can reach the configured worker and model. Screening is a precaution. Never include secrets. Private result folders retain a full plaintext copy of selected files. Remove these when no longer needed.
* The foreground process renews the claim, streams changes in polled job and agent status for up to 30 minutes and requests cancellation if the claim is lost. Stale runs cannot complete a replacement run. Inspect remote effects before retrying a blocked card. Cancellation is best effort.
* The [overflow workflow](docs/overflow.md) requires a scoped Fabric plan, explicit model and replay approval. Use only for replay safe work with a configured Fabric overflow node. This path has not been verified live in this plugin.
* Local checkpoints cover saved text only. Restoring a saved snapshot is tested separately. No automatic mid turn session migration, external side effect replay, continuous log forwarding or stock dispatcher replacement.

[Local setup measurements](docs/comparison.md). MIT license.


## Supervisor recovery

If the foreground process dies after submission, wait for Hermes to release the stale claim. With the same profile, authority and checkout, preview and approve the same card again. The plugin reads its private receipt and watches the existing Fabric job. A missing receipt after a submission attempt blocks replay. Check the actual job before taking action. Keep the profile private and on a local filesystem.

The loss smoke test kills the supervisor with SIGKILL after the receipt is saved. It forces lease expiry in a disposable board, reclaims the card and checks that exactly one scripted execution produced the final patch. The daemon and executor survive. The overflow smoke test exercises real Fabric planning with a scripted planner, checks the routed preview and exits before submission.

See [catalog readiness](docs/catalog.md) for installer limitations. The local profile install uses a reviewed checkout.

## Worker discovery and replay

Run `hermes fabric` to check paired nodes and estimated free slots. Unconfigured limits appear as unknown. Discovery makes no reservation. Fabric still chooses placement when you submit the job.

For an isolated task that only edits local files, include `--replay-safe` in both preview and approval. This flag changes the approval digest. While the supervisor is connected it asks Fabric for a checkpoint about every five seconds. A request alone does not establish recovery. For a direct job with one unknown attempt, the plugin looks up the latest acknowledged snapshot for that exact attempt and requests one replacement using its job revision. A second eligible runner must be reachable. Capsule routes leave recovery decisions to Fabric.

A replacement can repeat model calls and any work after the last cut. Do not enable replay for payments, deployments or other external writes. This saves workspace progress and does not guarantee a complete conversation transfer.

```sh
python scripts/worker_loss.py
```

The local test creates two paired daemon processes, disables placement on the authority until the other runner saves its edit, then kills that runner and checks the replacement against the acknowledged snapshot. The harness is scripted. No cloud accounts are used.

One local run on Fabric 0.5.0 took 13.336 seconds from killing the runner to applying and reading the final patch. The clock includes loss detection, replacement, completion, board checks and patch replay. Both daemons ran on the same Mac. Earlier pilots exposed missing acknowledgement parsing, a shell child that interfered with checkpointing, an unreliable inherited PWD and background Hermes default plugin installs during cleanup. The scripts disable lazy installs in their temporary profiles. This is a functional check, not a cloud latency estimate.

A separate run with independent worker home directories took 12.317 seconds. The Hermes card reached done, the old Fabric attempt was superseded and its replacement succeeded. Fabric still reported the underlying managed task as open. The plugin does not finalize that task. Neither test proves session migration or cloud failover.

## Check the integration

Use `python scripts/cancellation.py` to archive a running test card after an edit. It checks that Fabric cancels the job, the test process exits and no result is published. See [paired code checks](docs/comparison.md#paired-code-checks) for source revisions and behavior tests.

Fabric [keeps a job open for review](https://github.com/EfeDurmaz16/fabric/blob/71076b377d7abc25160b9263ec5ae5f3854fd110/docs/start/first-fleet.md#L150). A successful attempt supplies a review patch. The plugin marks that delivery on the Hermes board and leaves acceptance to the operator.

Use `python scripts/capacity.py` to hold one local slot busy and dispatch a second card to an idle peer. The test verifies both assigned node IDs, simultaneous execution and both patches. It runs two isolated daemons on one host with scripted harnesses. No cloud capacity is allocated.

## Pass changes to a dependent card

For two cards linked in Hermes, run the parent first. Once the child is ready, use the same board, checkout and profile.

```sh
hermes fabric CHILD_ID --parent PARENT_ID --repo /path/to/project --file src/example.py
```

Review the parent diff in the preview and repeat with the approval digest. Include all files touched by the parent. The plugin checks the delivery receipt, original revision and patch hash, then applies the parent patch inside a disposable checkout. The child receives that commit as its starting point. Its final patch includes both changes and applies directly to the original revision. Do not apply the parent separately. Run `python scripts/dependency.py` to verify this flow without a model.

Only one direct parent can supply changes. Other dependencies still gate readiness. Older results without a delivery receipt and saved overflow plans cannot be used as parent inputs. Keep the results directory private. Receipts protect against accidental mismatches and assume trusted local storage.

## Live progress

Run `python scripts/activity.py` to exercise the first tool signal. The scripted harness waits for the observer before it can finish. The plugin reads typed activity from the matching primary attempt and prints the first activity once per observed attempt. The elapsed time comes from the runner. It does not measure delivery latency. Polling backs off from 100 ms to one second while state remains stable. Brief intermediate states can be missed. Raw command arguments and model text are not forwarded.

Run `python scripts/burst.py` to test approved overflow and teardown with a local actuator. See [the test boundaries](docs/overflow.md#local-actuator-test).

### Reproduce a late result

Run `python scripts/cancellation.py --replace` on macOS or Linux. The test pauses the supervisor after the first edit, reclaims the real Hermes card, completes a replacement run, then lets the old local Fabric job finish. It checks that the old job still reports success, the replacement result stays on the card and the old run publishes no patch. The harness is scripted. A final status check avoids cancelling a job already observed as terminal. Status lookup and cancellation are separate calls, so a job can still finish between them.
