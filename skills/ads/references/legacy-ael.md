# Send AEL to an existing legacy GUI

Use the direct backend on the ADS server when an external command must run in the existing ADS 2020 Update 2 GUI. This route requires the qualified GEMX binary and an ADS session started with `-portmapper`. Check `docs/COMPATIBILITY.md` in the Bridge checkout. For ADS 2017.01, use the [workspace Relay workflow](ads2017-workspace.md) or [native batch](batch.md) for a staged netlist.

Open the intended workspace and handle any library prompts in ADS before binding a Bridge job. Opening a workspace can change the GUI process's working directory, which the Bridge includes in its identity check. After an intentional workspace switch, run `inspect` again before further jobs. Run the CLI as the owner of the ADS process. Confirm the reported installation and process identity. Choose one serial job at a time and record the target workspace and cellview from the design context.

Copy a complete AEL job into the private runtime directory and record its SHA-256. Use the checkout's job template, a fresh nonce and an application-level result body with matching `NONCE`, `STATUS` and `END`. Pass any global selector before the subcommand.

```bash
export PYTHONPATH="$bridge_checkout/src"
python3 -m ads_bridge_lite inspect
ADS_BRIDGE_LITE_ENABLE=1 timeout 30s python3 -m ads_bridge_lite run-job \
  --runtime-dir "$runtime" --job "$job" --job-sha256 "$sha256" --nonce "$nonce"
```

Check the expected workspace and exact lib/cell/view inside a mutating job before editing, and read back the target parameter. An AEL transport completion message alone provides delivery evidence. For a fresh solve, use a new netlist and the [batch workflow](batch.md), or use the Bridge's existing simulation lifecycle commands with this job's unique dataset and simulator.

For an existing schematic, the AEL workflow is to read its design context, verify its identity, and locate the named instance. Where supported, `db_update_parameters_ex(context, list(instance_name, parameter_name, new_value))` applies a parameter edit. Save the selected design and verify the change with a fresh parameter read or a new netlist from `de_netlist_create` and `de_netlist_save`. Use the installed AEL manual for the exact release, especially for units and parameter forms.
