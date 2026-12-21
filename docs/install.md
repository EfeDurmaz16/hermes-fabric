# Install from GitHub

Use a clean profile and review the pinned source first. Hermes labels this a custom source until the catalog maintainers approve it.

```sh
export HERMES_HOME="$(mktemp -d)"
hermes plugins install EfeDurmaz16/hermes-fabric --ref 8201884dd8378f300ef5f104d9a1389c904cb129
hermes plugins enable fabric
hermes fabric --help
```

## Local development installation

Tested on macOS with Git, uv, Python 3.14 and the Fabric 0.5.0 executable on PATH. Use a new shell and an empty working directory. The [Hermes v1.0.8 tag](https://github.com/NousResearch/hermes-agent/releases/tag/v1.0.8) points to the commit below. Its pyproject.toml reports 1.0.6, so use the Git revision to identify the tested source.

```sh
git clone --depth=1 --branch v1.0.8 https://github.com/NousResearch/hermes-agent.git
cd hermes-agent
test "$(git rev-parse HEAD)" = a6a705983d77be85fa50121eb5f7768f4f6c321d || exit 1
uv sync --frozen --python 3.14 --no-dev
. .venv/bin/activate
cd ..
fabric --version
git clone --branch codex/hermes-sprint https://github.com/EfeDurmaz16/hermes-fabric.git
cd hermes-fabric
git rev-parse HEAD
```

Inspect the plugin source. Only continue with a trusted checkout. Loading a local plugin executes Python in the CLI process. The branch can change. Record its hash and use a detached checkout at that revision for repeat tests.

```sh
export HERMES_HOME="$(mktemp -d)"
export HERMES_DISABLE_LAZY_INSTALLS=1 UV_OFFLINE=1
mkdir "$HERMES_HOME/plugins"
ln -s "$PWD" "$HERMES_HOME/plugins/fabric"
printf 'plugins:\n  enabled: [fabric]\n' > "$HERMES_HOME/config.yaml"
hermes plugins validate "$PWD"
hermes fabric --help
python -m unittest discover -s tests
python scripts/smoke.py
```

Validation warns about internal Kanban APIs. The direct catalog installer is not certified. No scan exception is requested. This manual installation uses an empty profile. Do not overwrite an existing config. The examples use private temporary profiles and local workers. They do not require access to your normal board or a model key.

The plugin has no separate Python dependencies. In the isolated offline profile, adding --install-deps attempted to prepare the standalone Hermes PM runtime and failed while validation still returned success. Use the plain validator above and check discovery and execution separately.
