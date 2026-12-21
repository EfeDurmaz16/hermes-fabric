# See active Fabric workers on one Hermes board

Use the [installation guide](install.md) and an isolated profile. Keep Hermes and the plugin on the board host. Pair trusted Fabric runners with the same authority. A remote runner needs its own execution environment. Do not copy the board database or a claim token to a runner.

Run `hermes fabric` to inspect paired capacity. Dispatch an approved card using the [README](../README.md). In another terminal on the same board host, with the same Hermes profile:

```sh
hermes fabric --workers
# For a named board
hermes fabric --workers --board engineering
```

Each JSON row joins the card ID and title to its current Hermes run, lane, Fabric job, attempt, assigned runner and last observed state. A pending claim can have null IDs. Completed cards leave this view. Assignment transitions remain in the card's fabric_worker events. The CLI does not need an active Fabric daemon to read the board.

The lease and heartbeat age describe the local supervisor. They cannot establish remote process health. Check Fabric for runner reachability. In automatic cloud mode the runner identifies the local proxy. It is not a sandbox ID.

## Reproduce without credentials

From this checkout with Hermes v1.0.8 and Fabric 0.5.0 on PATH:

```sh
python scripts/capacity.py
python scripts/cancellation.py
python scripts/cancellation.py --replace
python scripts/worker_loss.py
```

These use real local processes and a scripted model. The capacity test holds one slot busy, pairs a second daemon on loopback, checks both board rows against the actual assignments and verifies patch replay. The cancellation tests archive a running card or replace its claim. The loss test interrupts a runner after an acknowledged checkpoint. The [earlier cloud test](automatic.md#live-retest) predates this view.

## Boundaries

* Only explicitly approved Fabric cards are covered. There is no general remote Hermes profile registry, tool capability filter or native dashboard extension.
* The plugin writes transition metadata under the active claim. It uses the pinned Hermes internal event API. No remote HTTP route, raw logs or credentials are added to these events.
* Access follows the local board profile. Treat readers of the board as trusted. Check the full tracked tree and runner permissions before dispatch. File selection is not a confidentiality boundary for regular jobs.
* Cancelling a claim prevents stale completion. It cannot roll back external side effects. Enable replay only for safe tasks.
