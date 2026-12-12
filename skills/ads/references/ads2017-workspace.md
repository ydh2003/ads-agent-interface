# ADS 2017.01 existing workspace

Use an isolated, writable workspace copy. Check lib.defs, external libraries and PDK setup. Never assume a copied workspace owns every referenced library. Complete startup dialogs first. Use [native batch](batch.md) directly if only a netlist is needed. The 2017 GUI itself requires a display.

## Bind a selected GUI

On the ADS host, as the GUI owner, use the full checkout and a new private local runtime directory.

```bash
export PYTHONPATH="$checkout/src"
export ADS_BRIDGE_LITE_ENABLE=1
python3 -m ads_bridge_lite --ads-pid "$pid" install-relay --runtime-dir "$runtime"
```

In ADS Main, execute the printed RELAY_ADS_ACTION_1 and RELAY_ADS_ACTION_2 lines and check the menu. If the build creates menus only during startup, use `examples/relay_menu_hook.ael` in a dedicated GUI's startup setup. Set `ADS_BRIDGE_RELAY_BOOTSTRAP` to a private file path before launching. While product selection is open run install-relay against the new PID and link that path to the reported bootstrap. Complete selection. Repeat after restart. Verify `RELAY_READY=true` and the expected ADS_CWD using `python3 -m ads_bridge_lite --ads-pid "$pid" inspect --transport relay --runtime-dir "$runtime"`.

## Select the relay trigger

`--relay-trigger auto` looks up the exact ADS PID through AT-SPI before using X11. Explicit `atspi` requires gdbus and desktop accessibility. For a new qualified GUI start with `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` and a working desktop accessibility bus. An explicit AT-SPI failure does not send a second request via X11. X11 needs an unlocked display, xwininfo, xprop, libX11 and libXtst. It can change focus and move the pointer. Dismiss Get Started and any ADS popup manually. Configure --display, --xauthority, --menu-x, --menu-y at install time if necessary.

## Read, edit and netlist

```bash
script="$checkout/skills/ads/scripts/legacy_design.py"
cmd=(python3 "$script" --ads-pid "$pid" --runtime-dir "$runtime" --workspace "$workspace" --cellview "$cellview")
"${cmd[@]}" --run-dir "$read_run" read --instance R1 --parameter R
# Only after checking the live ADS mapping, physical path, and exact BEFORE string:
"${cmd[@]}" --verified-library "$library_dir" --run-dir "$new_run" --dataset "$expected_ds" \
  set --instance R1 --parameter R --expect '50 Ohm' --value '75 Ohm'
```

`set` requires both operator verification of the live mapping and one simple, local DEFINE in lib.defs. Included-only, ambiguous and external definitions are not supported for writes. A matching local writePath and a private plain cell/schematic/sch.oa are required when present; indirect mapping still needs independent review. If uncertain, stop at read. The parser cannot establish GUI state or detect every indirect alias. Saving can include unrelated dirty edits. Verify by a separate read after saving. Each call needs a new run directory. `.ads-design/bridge.stdout` contains the AEL receipt and `.ads-design/nonce` identifies the bridge record. On timeout, inspect before retrying. `netlist` extracts without editing. Stage required model dependencies. A schematic named resistor_freq generated resistor_freq.ds instead of circuit.net.ds in qualification. See [custom AEL](legacy-ael.md) and the full checkout's docs/AGENT_USAGE.md for nonce, scope and recovery rules.
