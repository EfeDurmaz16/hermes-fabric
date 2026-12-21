# Local workspace measurements

The initial clone based prototype rejected the complete Fabric and Capsule trees in all six attempts. A content rule matched tracked text. This does not establish that either repository contains a credential. The revised implementation exports selected blobs without history. Repeat from sibling checkouts at the commits below.

```sh
python scripts/compare.py --pairs 3 ../fabric --file LICENSE --file crates/fabric-bridge/src/frames.rs
python scripts/compare.py --pairs 3 ../capsule --file LICENSE --file packages/core/src/canonical.ts
```

Each pair compares Git tree entries byte for byte. Direct measures listing existing files. Ready includes creating an isolated Git repository. The final two durations are cumulative through inspection and cleanup. This measures setup overhead only. No agent, model, or cloud execution was timed.

```csv
repo,revision,pair,entries,direct_ms,ready_ms,isolated_inspected_ms,isolated_total_ms,status
fabric,d235bfac448584ed918d83e707a4c51600cb7d28,1,2,80.326,761.836,799.0,826.156,ok
fabric,d235bfac448584ed918d83e707a4c51600cb7d28,2,2,23.984,847.79,865.756,871.134,ok
fabric,d235bfac448584ed918d83e707a4c51600cb7d28,3,2,34.567,659.823,686.139,699.435,ok
capsule,5b73569003c69acd30a45ea52a15b5bb97e9668e,1,2,54.911,629.023,661.023,669.147,ok
capsule,5b73569003c69acd30a45ea52a15b5bb97e9668e,2,2,39.812,280.105,337.102,357.702,ok
capsule,5b73569003c69acd30a45ea52a15b5bb97e9668e,3,2,33.565,324.443,375.634,394.413,ok
```

## Paired code checks

Run with Node 22.23, Git, Hermes and Fabric on PATH in the activated Hermes environment. Use clones containing [Fabric 71076b3](https://github.com/EfeDurmaz16/fabric/commit/71076b377d7abc25160b9263ec5ae5f3854fd110) and [Capsule 8e823ef](https://github.com/EfeDurmaz16/capsule/commit/8e823ef0c0563224eb2f03cc8b373582d8e3971f).

```sh
python scripts/repo_check.py ../fabric ../capsule
```

Each case extracts one committed TypeScript file and verifies that the new behavior fails on the original. Two fresh Kanban cards execute the same scripted edit. One uses the board API and direct local command, the other uses the plugin and Fabric daemon. Both apply the patch to a clean checkout and run a Node assertion. Final bytes must match.

| Change | Direct ms | Plugin ms | Verification |
| --- | ---: | ---: | --- |
| Expose cap on FrameTooLargeError | 942.9 | 2285.7 | cap and length match |
| Serialize sparse array holes as null | 127.1 | 2280.2 | sparse array and key order pass |

One pair per file. Direct first on Fabric, plugin first on Capsule. Time starts after card creation, checkout preparation and any plugin preview, ending after patch replay and verification. The direct process runs inside the Python driver. The plugin incurs an extra CLI startup, workspace isolation and polling. These numbers measure local overhead. No inference, full repository build or user productivity was measured.
