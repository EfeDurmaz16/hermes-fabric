# One Hermes card across two providers

[Raw events](session-live.jsonl) from one live run with plugin 2e90f38. The plugin's board.run_card claimed a synthetic card, renewed its lease and checked ownership before authorizing each step of the [Fabric session example](https://github.com/EfeDurmaz16/fabric/tree/71076b377d7abc25160b9263ec5ae5f3854fd110/examples/hermes). Fabric's TypeScript recovery API handled both attempts. Capsule verified the file manifest. This exercises planned recovery under the plugin supervisor. It does not test automatic overflow from the normal CLI, an unexpected cloud outage or arbitrary user projects.

| Event | Elapsed seconds |
| --- | ---: |
| First two messages persisted in E2B | 48.731 |
| Workspace and SQLite checkpoint saved, 26,670 bytes | 49.743 |
| E2B deletion confirmed by 404 | 50.476 |
| Daytona verified both files | 60.698 |
| Same session reached four messages | 73.060 |
| Daytona deletion confirmed by 404 and checks passed | 74.783 |

The restore interval was 10.222 seconds from confirmed deletion. The second turn recalled a random value absent from its new prompt and implemented twice using the previously repaired add function. Both assertions passed. The local host relayed two Sol requests through the ChatGPT subscription. No login tokens or board database were sent to the guests. Timing starts inside the Fabric example and excludes local setup and final board update.

## Reproduce

Use the pinned Fabric revision above and follow its examples/hermes/try.sh dependency setup through the build steps only. Do not launch session.py separately. Use Hermes db230aed6d41b1bd3e48133980a7b491474c0bee with Python 3.14, Capsule 8e823ef0c0563224eb2f03cc8b373582d8e3971f and absolute paths. Set FABRIC and CAPSULE to the checkout roots. From the plugin root, with the Hermes environment activated, test locally with Bun.

```sh
CAPSULE_CORE="$CAPSULE/packages/core/src/artifact-manifest.ts" python scripts/provider_session.py "$FABRIC"
```

Live mode uses one E2B and one Daytona sandbox with a ten minute limit each. It may incur charges. Use a current Codex ChatGPT login, a private mode 0600 PI_PROVIDER_FILE containing E2B_API_KEY and DAYTONA_API_KEY and a clean Linux HERMES_BUNDLE from the pinned build-linux.sh. Export these two paths. Check credits first. The example expects the compiled Fabric SDK and Capsule core, Node 22 and installed provider SDKs.

```sh
PI_FREE_CONFIRMED=yes CAPSULE_CORE="$CAPSULE/packages/core/dist/index.js" CAPSULE_PI_DIR="$CAPSULE/node_modules/.pnpm" python scripts/provider_session.py "$FABRIC" --live
```

Require two verified404 events, a stable session ID, passed true and a final done card. Check provider dashboards if cleanup is interrupted.
