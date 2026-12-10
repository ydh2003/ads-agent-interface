# ADS Bridge Lite v1 — Operational Guide

This is the primary operating guide for users and automation agents. Reading
the Python source is not required for normal operation.

![ADS Bridge Lite architecture](images/ads-bridge-lite-architecture.png)

## 1. Capability boundary

ADS Bridge Lite provides:

```text
inspect                 Discover one existing ADS process without sending AEL
run-job                 Execute one complete raw AEL job
sim-snapshot            Capture the pre-launch hpeesofsim baseline
wait-simulation         Wait for one new simulator and fresh result evidence
dump-dataset            Export a dataset with the official ADS dsdump tool
wait-simulator-exit     Verify that an exact simulator identity has exited
```

The bridge does not:

- start, stop, restart, or kill ADS;
- create design intent or decide which components to place;
- interpret application-specific AEL errors;
- scrape the ADS Message List;
- execute concurrent jobs;
- close unknown GUI windows or modal dialogs automatically.

## 2. Fixed prerequisites

```text
ADS release: ADS 2020 Update 2 on Linux
ADS state: already running
ADS instance count for the selected user: exactly one
Request model: serial
Default runtime directory: /home/<user>/ads-bridge-lite-runtime
Result file: <runtime-dir>/result.txt
Default dsdump: /opt/ADS2020/bin/dsdump
```

The current GEMX ABI accepts only the qualified `libgemx_nvt.so` SHA-256. Stop
on a hash mismatch. Do not bypass the compatibility gate.

## 3. Choose an invocation form

Run the bridge on the Linux ADS server. Direct source execution is recommended
because it works without pip, network access, or third-party runtime packages:

```bash
cd ads-bridge-lite
export PYTHONPATH="$PWD/src"
python3 -m ads_bridge_lite --help
```

If the server already has a suitable packaging toolchain, an optional virtual
environment installation provides the shorter `ads-bridge-lite` command:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e . --no-build-isolation
ads-bridge-lite --help
```

The remaining examples use `ads-bridge-lite` for readability. In the
recommended direct-source mode, replace it with
`python3 -m ads_bridge_lite`; all arguments and outputs are identical.

## 4. Global argument order

`--ads-user` and `--proc-root` are global arguments and must appear before the
subcommand:

```bash
ads-bridge-lite --ads-user "$USER" inspect
```

Do not use:

```bash
ads-bridge-lite inspect --ads-user "$USER"
```

## 5. Standard preparation for every task

### 5.1 Read-only inspection

```bash
ads-bridge-lite --ads-user "$USER" inspect
```

Require:

```text
ADS_INSTANCE_COUNT=1
LIBGEMX_SUPPORTED=true
```

Never reuse a PID, start tick, portmapper, or library path from an old report.

### 5.2 Author a complete AEL job

Use [`JOB_CONTRACT.md`](JOB_CONTRACT.md) and
[`../examples/job_template.ael.in`](../examples/job_template.ael.in).

Every job should use:

```text
a unique nonce
a unique AEL symbol prefix
a fixed result file
one final STATUS
a matching END
a whole-job on_error handler
an optional PHASE field
```

### 5.3 Transfer and verify

For non-trivial jobs use:

```text
local file
  -> SCP to the fixed runtime directory
  -> local SHA-256
  -> remote SHA-256
  -> exact match
```

The bridge does not perform SCP for the caller.

## 6. Execute one AEL job

![run-job lifecycle](images/ads-bridge-lite-run-job.png)

```bash
export ADS_BRIDGE_LITE_ENABLE=1

timeout 30s python3 -m ads_bridge_lite \
  --ads-user "$USER" \
  run-job \
  --runtime-dir "/home/$USER/ads-bridge-lite-runtime" \
  --job "/home/$USER/ads-bridge-lite-runtime/job-example-001.ael" \
  --job-sha256 '<remote-verified-sha256>' \
  --nonce 'example-001'
```

Success requires at least:

```text
AEMX_SEND_RESULT=1
TERMINAL_TYPE=8
ADS_PID_UNCHANGED=true
RESULT_NONCE_MATCH=true
JOB_STATUS=OK
```

`TERMINAL_TYPE=8` alone is not application success.

Exit codes:

```text
0   The AEL result contains STATUS=OK
10  The AEL result contains STATUS=ERROR
2   Discovery, compatibility, transport, identity, or result-contract error
```

## 7. DC simulation lifecycle

![simulation lifecycle](images/ads-bridge-lite-simulation-lifecycle.png)

Split one simulation task into observable stages.

### S0 — Build, save, and netlist

Use `run-job` for the build/netlist AEL job. Confirm the intended instances,
connections, netlist, and dataset name before launching the simulator.

### S1 — Capture the simulator baseline

Run before the launch job:

```bash
python3 -m ads_bridge_lite \
  --ads-user "$USER" \
  sim-snapshot
```

Save:

```text
SIM_SNAPSHOT_EPOCH=<timestamp>
SIM_BASELINE_COUNT=<count>
SIM_BASELINE=<pid:start_ticks>
```

Existing simulators belong to the baseline and must not be attributed to the
new task.

### S2 — Launch the simulation

Use a unique dataset name in the launch job, for example:

```ael
db_set_dataset_name(context, "bridge_task_001");
de_set_simulation_dataset("bridge_task_001");
de_set_simulation_host("local");
de_analyze();
```

`STATUS=OK` from this job means the launch call returned. It does not prove
that the solver completed.

### S3 — Wait for completion evidence

```bash
python3 -m ads_bridge_lite \
  --ads-user "$USER" \
  wait-simulation \
  --dataset /path/to/workspace/data/bridge_task_001.ds \
  --started-after '<SIM_SNAPSHOT_EPOCH>' \
  --log /absolute/path/to/simulation.log \
  --require-log-marker 'DC convergence achieved' \
  --timeout 60
```

If the baseline was not empty, add one `--baseline PID:START_TICKS` argument
for every saved identity.

Success includes:

```text
SIMULATION_COMPLETION_EVIDENCE=PASS
SIM_PID=<exact-pid>
SIM_START_TICKS=<exact-start-ticks>
DATASET=<absolute-path>
DATASET_SIZE=<bytes>
DATASET_SHA256=<sha256>
SIM_LOG_MARKER_FOUND=DC convergence achieved
```

The wait requires:

- exactly one new `hpeesofsim` outside the baseline;
- an unchanged exact PID/start-tick identity while waiting;
- a non-empty dataset created or updated after the snapshot;
- stable dataset size and mtime during the settle window;
- every caller-supplied log marker.

The bridge does not close `Missing Source` or other modal dialogs. If no new
simulator or dataset appears, stop and inspect ADS without killing it.

### S4 — Export numerical data

```bash
python3 -m ads_bridge_lite dump-dataset \
  --dataset /absolute/path/to/bridge_task_001.ds \
  --dsdump /opt/ADS2020/bin/dsdump \
  --timeout 30
```

The bridge returns the official raw `dsdump` text. The caller is responsible
for interpreting vectors, units, directions, and physical consistency.

### S5 — Release the simulator

Execute a separate AEL job containing:

```ael
de_release_simulator();
```

The release job must follow the same nonce/STATUS/END contract. Do not replace
the official release with `kill`, `pkill`, or another signal.

### S6 — Verify the exact exit

```bash
python3 -m ads_bridge_lite \
  --ads-user "$USER" \
  wait-simulator-exit \
  --simulator '<SIM_PID>:<SIM_START_TICKS>' \
  --timeout 10
```

Success:

```text
EXACT_SIMULATOR_EXITED=true
```

On timeout, report the failure. Do not kill the simulator or ADS.

## 8. Failure interpretation

| Observation | Meaning | Required response |
|---|---|---|
| `LIBGEMX_SUPPORTED=false` | The ADS ABI is not qualified | Stop; do not bypass the hash |
| DONE without a matching `END` | Load, syntax, runtime, or incomplete-result failure | Preserve the raw result and inspect ADS |
| `JOB_STATUS=ERROR` | AEL returned a structured application error | Preserve all fields and interpret them at the caller layer |
| Multiple new simulators | The task cannot be attributed to one exact process | Stop; do not guess a PID |
| No new simulator | Launch failure, modal dialog, or delayed start | Inspect ADS and the job result |
| Dataset is not fresh | The file may belong to an older run | Use a unique dataset name |
| Required marker missing | Completion is not proven | Do not interpret numerical results |
| `dsdump` exits non-zero | Dataset or tool failure | Preserve stderr and stop |
| Exact simulator remains alive | Official release did not complete | Report; do not kill it |

## 9. Minimum task report

Record at least:

```text
ADS identity before and after
job local and remote SHA-256
transport terminal type and payload
raw AEL result
simulator baseline
exact new simulator identity
dataset path, size, and SHA-256
required log markers
raw dsdump output
release job result
exact simulator exit result
```

## 10. Current evidence level

```text
run-job implementation              LOCAL_TESTED, REMOTE_NOT_YET_QUALIFIED
simulation lifecycle implementation LOCAL_TESTED, REMOTE_NOT_YET_QUALIFIED
underlying Route A/load/DC evidence  PRIOR_DEMO_DYNAMIC_PASS
```

Do not describe the migrated repository as production-qualified until the
real ADS qualification in [`QUALIFICATION.md`](QUALIFICATION.md) is complete.
