# ADS Bridge Lite

为 Keysight ADS 提供 Agent 控制的接口/桥接服务

This repository provides an agent skill for Keysight ADS and a short-lived
command-line bridge for sending complete AEL jobs to an already-running ADS
GUI on Linux.

## ADS Skill

Copy [`skills/ads` from `main`](skills/ads/) into your agent's skill directory
to use `$ads`. Set up your own [SSH alias and ADS installation profile](skills/ads/references/profiles.md)
with the server's ADS license environment. Give the agent the profile and the
netlist or workspace you want to use.

| Tested ADS release | Workflows available from this checkout |
| --- | --- |
| 2017.01 | Batch solve and export. [Submit AEL with a schematic in front](skills/ads/references/ads2017-workspace.md#select-the-relay-trigger) using AT-SPI or the X11 fallback. [Read or edit an existing workspace](skills/ads/references/ads2017-workspace.md) with the Relay and native solver. |
| 2020 Update 2 | Batch solve and export. [Submit AEL jobs to a running GUI](skills/ads/references/legacy-ael.md) on the qualified v1 GEMX build. The v1 live check covered reading the workspace. |
| 2025 | Batch solve and export. [Read or edit schematics and generate netlists](skills/ads/references/python.md) with bundled Python, including [headless editing](skills/ads/references/python.md#run-without-an-x11-server) on Linux build 610. The same-GUI workflow uses a separately installed ADSmcp add-on and the supplied compatibility patch for build 610. |

See the [validation record](docs/ADS_AGENT_WORKFLOW_VALIDATION.md) for tested builds and workflows.

## ADS 2020 Update 2 direct AEL bridge

The bridge does not start, stop, restart, or kill ADS. It discovers one ADS
process owned by the selected user, freezes its identity, verifies the GEMX
library, sends one `load("job.ael")` command, validates the AEL-authored result,
and checks that the ADS identity did not change.

## Why a bridge is needed

ADS can execute powerful AEL automation inside its own process, but an external
program does not have a simple, stable, version-neutral API for evaluating AEL
inside the user's existing ADS GUI session.

This statement is limited to the legacy environment qualified by this project,
currently ADS 2020 Update 2. Newer ADS releases may provide additional official
automation or agent-oriented interfaces; evaluate those supported interfaces
before choosing this bridge. ADS Bridge Lite does not claim that every ADS
release lacks direct automation support.

Writing an AEL file is not enough: the running ADS process must be instructed
to load it. Starting another ADS process may open a different workspace,
consume another license, conflict with design locks, or lose the state of the
current session. Mouse-and-keyboard GUI automation is also fragile because it
depends on window focus, display state, dialogs, and release-specific menus.

ADS Bridge Lite fills only this narrow gap. It verifies one existing ADS
process, sends one complete `load("job.ael")` request, validates both transport
completion and the AEL-authored result, and confirms that the ADS process did
not change. It intentionally avoids a resident server, a schematic DSL, and a
generic cross-version RPC layer.

For the technical background and the lessons from earlier bridge designs, see
[`docs/TECHNICAL_RATIONALE.md`](docs/TECHNICAL_RATIONALE.md).

## Direct GEMX compatibility

The first release intentionally has a narrow compatibility boundary:

- Linux x86_64 ADS host;
- ADS 2020 Update 2;
- one `hpeesofde` process for the selected user;
- one serial job at a time;
- one specifically qualified `libgemx_nvt.so` SHA-256;
- Python 3.6 or later, with Python 3.6.8 as the initial server target;
- Python standard-library runtime dependencies only.

Other ADS releases and GEMX binaries are rejected rather than guessed. See
[`docs/COMPATIBILITY.md`](docs/COMPATIBILITY.md).

## Commands

```text
inspect                 Discover the existing ADS process without sending AEL
check-update            Check public version tags
install-relay           Prepare the AEL relay bootstrap for a selected ADS GUI
run-job                 Execute one complete AEL job
sim-snapshot            Record the current hpeesofsim baseline
wait-simulation         Wait for one new simulator and fresh result evidence
dump-dataset            Export an ADS dataset with the official dsdump tool
wait-simulator-exit     Verify that an exact simulator identity has exited
```

## Run on the ADS server

The bridge runs on the same Linux server and as the same operating-system user
as the existing ADS process. A local workstation may prepare AEL files and
invoke the server through SSH; it does not need to install or run this Python
package.

### Recommended: run directly from source

This mode requires no pip installation, no network access, and no third-party
runtime package. It is the recommended choice for offline, older, or tightly
managed ADS servers:

```bash
cd ads-bridge-lite
export PYTHONPATH="$PWD/src"
python3 -m ads_bridge_lite --help
```

Set `PYTHONPATH` in each new shell, or place the equivalent setting in the
site's job wrapper. Do not copy the source tree into the system Python.

### Optional: install in a virtual environment

Use this only when the server already has a suitable pip, setuptools, and
wheel toolchain. `--no-build-isolation` prevents pip from creating an isolated
build environment that may try to download build requirements:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e . --no-build-isolation
ads-bridge-lite --help
```

This optional method only creates a convenient `ads-bridge-lite` command. It
does not add runtime capabilities, and it is not required for normal use.

Windows, macOS, and Linux workstations may be used for authoring and local
tests. Live GUI operations require a supported Linux ADS installation.

## Version notifications

`inspect` and `run-job` check the public GitHub version tags. A newer version
produces an `ADS_BRIDGE_UPDATE_AVAILABLE=` notice on stderr. A successful
lookup is cached for a day and an unavailable lookup is retried after ten
minutes. When the API is rate limited, the check uses GitHub's public feed
of recent tags. These checks leave the installed version and ADS results intact.
Use `ADS_BRIDGE_LITE_UPDATE_CHECK=0` to skip automatic checks on an offline
host. Check manually with `python3 -m ads_bridge_lite check-update`, or add
`--json` for an agent. See the [troubleshooting and issue workflow](skills/ads/references/troubleshooting.md).

## Direct GEMX quick start

ADS must already be running. First perform read-only discovery:

```bash
export PYTHONPATH="$PWD/src"
python3 -m ads_bridge_lite --ads-user "$USER" inspect
```

Continue only when the output reports:

```text
ADS_INSTANCE_COUNT=1
LIBGEMX_SUPPORTED=true
```

Prepare a complete AEL file using
[`examples/job_template.ael.in`](examples/job_template.ael.in), place it in the
fixed runtime directory, and verify its SHA-256 locally and remotely.

```bash
runtime_dir="/home/$USER/ads-bridge-lite-runtime"
job="$runtime_dir/job-example-001.ael"
sha256sum "$job"
```

Then execute it under an external timeout:

```bash
export ADS_BRIDGE_LITE_ENABLE=1

timeout 30s python3 -m ads_bridge_lite \
  --ads-user "$USER" \
  run-job \
  --runtime-dir "$runtime_dir" \
  --job "$job" \
  --job-sha256 '<verified-sha256>' \
  --nonce 'example-001'
```

A successful job includes at least:

```text
AEMX_SEND_RESULT=1
TERMINAL_TYPE=8
ADS_PID_UNCHANGED=true
RESULT_NONCE_MATCH=true
JOB_STATUS=OK
```

`TERMINAL_TYPE=8` alone proves only transport completion. The current nonce,
one valid `STATUS`, and a matching `END` are required for application success.

## Exit codes

```text
0   AEL result contains STATUS=OK
10  AEL result contains STATUS=ERROR
2   Discovery, compatibility, transport, identity, or incomplete-result error
```

## Safety model

- ADS must be started by the user before the CLI runs.
- The CLI never starts, stops, restarts, or kills ADS.
- GEMX execution must be wrapped in an external `timeout`.
- A timeout may terminate only the short-lived CLI process.
- Simulator release is requested through an AEL job using
  `de_release_simulator()`; Python never signals the simulator.
- Job files must remain inside the fixed runtime directory and match the
  supplied SHA-256.
- Every job revalidates the ADS identity before and after execution.

## Documentation

- [`docs/README.md`](docs/README.md): documentation map by audience
- [`docs/AGENT_USAGE.md`](docs/AGENT_USAGE.md): complete operational workflow
- [`docs/JOB_CONTRACT.md`](docs/JOB_CONTRACT.md): AEL result contract
- [`docs/COMPATIBILITY.md`](docs/COMPATIBILITY.md): supported environment
- [`docs/QUALIFICATION.md`](docs/QUALIFICATION.md): current evidence status
- [`docs/TECHNICAL_RATIONALE.md`](docs/TECHNICAL_RATIONALE.md): why the bridge is necessary
- [`docs/developer/zh-CN/README.md`](docs/developer/zh-CN/README.md): Chinese developer documentation

## Development checks

```bash
export PYTHONPATH="$PWD/src"
python3 -m unittest discover -s tests -v
python3 -m ads_bridge_lite --help
```

The current implementation is an alpha release. Local tests pass, but the new
repository build must complete real ADS qualification before being described
as production-ready.
