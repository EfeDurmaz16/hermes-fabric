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
