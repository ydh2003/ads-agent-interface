# Edit an existing ADS 2017 workspace and simulate it

Use the configured [SSH alias and ADS installation profile](profiles.md). Work
on an ADS workspace copy with writable design libraries. Preserve its `lib.defs`,
PDK setup, and model dependencies. A copied `lib.defs` can still point to an
original writable library. Resolve the target library location before editing.
Open the copy in the intended GUI and finish any product and library prompts.

## Bind the open GUI

Run the bridge on the ADS host as the same Linux user who owns the GUI. The
host needs Python 3.6+, `xwininfo`, `xprop`, `libX11.so.6` and `libXtst.so.6`.
Use an unlocked X11 desktop. Relay submission briefly uses the mouse and
window focus in that desktop.

```bash
export PYTHONPATH="$checkout/src"
export ADS_BRIDGE_LITE_ENABLE=1
python3 -m ads_bridge_lite --ads-pid "$pid" install-relay --runtime-dir "$runtime"
```

Choose a private runtime directory on the ADS host's local filesystem. With the ADS **Main** window
active, run the two lines printed as `RELAY_ADS_ACTION_1` and `RELAY_ADS_ACTION_2`
in the AEL command entry. Check that **ADS Bridge** appears in Main's menu bar.
The bootstrap binds the Relay to this ADS process. Repeat the setup after ADS
restarts. When several sessions are open, use the exact ADS PID. Inspect it
before each series of jobs.

```bash
python3 -m ads_bridge_lite --ads-pid "$pid" inspect --transport relay --runtime-dir "$runtime"
```

Require `RELAY_READY=true` and check `ADS_CWD` against the intended workspace.
If the installation uses different X11 settings or menu placement, the
installer accepts `--display`, `--xauthority`, `--menu-x`, and `--menu-y`.

If a build only creates the menu during startup, use the checkout's
`examples/relay_menu_hook.ael` in a dedicated GUI's ADS startup menu setup.
Set `ADS_BRIDGE_RELAY_BOOTSTRAP` to a private file path before launching ADS.
With the product selection dialog still open, run `install-relay` against the
new ADS PID, then link that path to the reported `RELAY_BOOTSTRAP` file.
Complete product selection and check the relay. This is the startup sequence
used for the ADS 2017 qualification.

## Read, edit, extract, and solve

Use the exact `library:cell:schematic` and run `read` first. The AEL receipt in
`.ads-design/bridge.stdout` reports `BEFORE`. Use the ADS display spelling of
that value as `--expect`. Each action uses a fresh run directory.

```bash
script="$checkout/skills/ads/scripts/legacy_design.py"
python3 "$script" --ads-pid "$pid" --runtime-dir "$runtime" \
  --workspace "$workspace" --cellview "$cellview" --run-dir "$read_run" \
  read --instance R1 --parameter R

python3 "$script" --ads-pid "$pid" --runtime-dir "$runtime" \
  --workspace "$workspace" --cellview "$cellview" --run-dir "$solve_run" \
  --dataset "$expected_dataset" \
  set --instance R1 --parameter R --expect '50 Ohm' --value '75 Ohm'
```

`set` verifies the live parameter before saving the schematic and exports the
complete schematic netlist. `netlist` extracts without changing a parameter.
`--dataset` runs the existing [native batch helper](batch.md) on the exact
generated netlist and exports a new dataset. With no `--dataset`, inspect the
netlist first and run the batch helper separately. Stage external files needed
by relative model and data references under the run directory. Choose the
expected dataset filename from the netlist and the simulator settings. Check
the receipts, netlist, and dataset export before reporting results. On timeout
or partial failure, inspect the existing GUI and on-disk copy before retrying.

On the tested ADS 2017 build, the generated `TopDesignName` for a schematic
named `resistor_freq` wrote `resistor_freq.ds` even though the solver input was
`circuit.net`. Use the actual dataset name when available.

## Run your own native AEL

For operations such as changing wiring or other schematic edits, author a
complete AEL file for the installed ADS version. Use `run-job --transport
relay` with the same PID, workspace and runtime. The helper's fixed commands
are shortcuts. The bridge accepts a complete AEL job with the nonce and result
contract described in the checkout's `docs/JOB_CONTRACT.md`.

```bash
python3 -m ads_bridge_lite --ads-pid "$pid" run-job --transport relay \
  --runtime-dir "$runtime" --workspace "$workspace" --job "$job" \
  --job-sha256 "$sha256" --nonce "$nonce"
```
