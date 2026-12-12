# Legacy bridge operation

Prefer [native workflows](../skills/ads/references/operations.md) whenever the task does not require the exact running GUI. The CLI never starts, stops, restarts or kills ADS. Only send trusted complete AEL. Run as the ADS owner, with one private runtime per session. Resolve installation, owner, PID, start ticks and workspace first. Do not use stale process identifiers.

![Run job](images/ads-bridge-lite-run-job.png)

## Bind and deliver

From the full checkout use `export PYTHONPATH="$PWD/src"`. Choose `direct` only for the [qualified 2020 library](COMPATIBILITY.md). Otherwise use the [2017 Relay installation and trigger procedure](../skills/ads/references/ads2017-workspace.md). Relay does not require a GEMX library or portmapper. Use `--relay-trigger atspi` to forbid X11 fallback. Dismiss existing popups yourself.

```bash
python3 -m ads_bridge_lite --ads-pid "$pid" inspect --transport "$route" --runtime-dir "$runtime"
ADS_BRIDGE_LITE_ENABLE=1 timeout 30s python3 -m ads_bridge_lite --ads-pid "$pid" run-job \
  --transport "$route" --runtime-dir "$runtime" --workspace "$workspace" --require-install "$HPEESOF_DIR" \
  --job "$job" --job-sha256 "$sha256" --nonce "$nonce"
```

Require LIBGEMX_SUPPORTED=true for direct, RELAY_READY=true for Relay. Use an external timeout for GEMX. The [AEL contract](JOB_CONTRACT.md) now requires exactly one initial NONCE, one STATUS and one final matching END, each on its own line. `--expected-marker` matches an entire field line. Follow [the example](../examples/job_template.ael.in); create a new nonce and prefix for every task. Exit 0 means AEL OK only; 10 means AEL ERROR; 2 means a bridge failure. Read `receipts/<nonce>.json`: `not_sent`, `dispatched_unknown` or `completed` plus job_status. Treat any missing/uncertain receipt conservatively. Inspect live state and result.txt before another job; never automatically retry an interrupted mutation.

## GUI solver observation only

![Simulation lifecycle](images/ads-bridge-lite-simulation-lifecycle.png)

Use a unique absolute dataset, a dedicated run log and a known simulator working directory. Snapshot before a separate launch job (`de_analyze()`); include each printed SIM_BASELINE as a separate `--baseline PID:TICKS` argument, or use an empty Bash array if none.

```bash
python3 -m ads_bridge_lite sim-snapshot --log "$log"
# After launching the job, supply the snapshot epoch, cursor and baseline tokens.
python3 -m ads_bridge_lite wait-simulation "${baseline_args[@]}" --dataset "$dataset" \
  --started-after "$epoch" --log "$log" --log-cursor "$cursor" --sim-cwd "$sim_cwd" \
  --require-log-marker 'DC convergence achieved' --timeout 60
python3 -m ads_bridge_lite dump-dataset --dataset "$dataset" --dsdump "$HPEESOF_DIR/bin/dsdump"
```

Only new log bytes are considered. A changed log identity, ambiguity or unexpected cwd requires investigation. `SIMULATION_COMPLETION_EVIDENCE=OBSERVED` is not proof that the file belongs to this job or that all requested results are valid. Match the unique dataset, session, log, sweep, units and values before reporting success. If ownership is confirmed, release only via a separate `de_release_simulator()` AEL job, then `python3 -m ads_bridge_lite wait-simulator-exit --simulator "$token"`. Do not signal ADS or the simulator. Permission and observation failures are not proof of exit.

Use `check-update --json` for an explicit public tag lookup. Inspect and run-job do not check online unless `ADS_BRIDGE_LITE_UPDATE_CHECK=1`. See [qualification](QUALIFICATION.md) and [troubleshooting](../skills/ads/references/troubleshooting.md).
