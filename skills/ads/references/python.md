# Schematic editing through the official Python SDK

Use the selected installation's bundled CPython, `keysight.ads.de` and `keysight.ads.de.db_uu`. Some Linux builds need an X display even in standalone automation mode. Use the site's display or a task-owned Xvfb. Confirm the exact release by reporting `de.product_version()`. For supported calls and design-specific operations, use the manual installed with that build. [Keysight Design Environment Python API](https://docs.keysight.com/de2025)

## Standalone automation

Place [design.py](../scripts/design.py) on the server. On a working copy, use the selected profile and exact cellview. The edit requires the previous value and verifies the value before saving.

```bash
source "$profile"
"$ADS_PYTHON" "$helpers/design.py" --workspace "$workspace" --cellview "$cellview" \
  read --instance Rseries --parameter R
"$ADS_PYTHON" "$helpers/design.py" --workspace "$workspace" --cellview "$cellview" \
  set --instance Rseries --parameter R --expect '50 Ohm' --value '75 Ohm'
"$ADS_PYTHON" "$helpers/design.py" --workspace "$workspace" --cellview "$cellview" \
  netlist --output "$run_dir/circuit.net"
```

Use the `ADS_DESIGN` output to verify the workspace, cellview, build and value. Run a separate read after saving when persistence matters. Pick the expected dataset name from the generated netlist and solver configuration before using [the batch helper](batch.md). For the two-port schematic, `TopDesignName` in the netlist yields `TwoPort.ds` on ADS 2025.

### Run without an X11 server

On the qualified Linux ADS 2025 `610.shp` build, add `--headless` before
the action to use the bundled Qt offscreen platform in a new Python process.
This works on a saved workspace copy. The SDK checks for a nonempty
`DISPLAY` at import, so the helper supplies an invalid display address in
its own process and clears the X11 and Wayland session settings.

```bash
source "$profile"
"$ADS_PYTHON" "$helpers/design.py" --headless --workspace "$workspace" \
  --cellview "$cellview" read --instance Rseries --parameter R
```

The same flag works for `set` and `netlist`. Verify the build and
`"in_gui": false` in the `ADS_DESIGN` result. Continue with [native batch](batch.md)
for the generated netlist.

[create_two_port.py](../scripts/create_two_port.py) builds an independent workspace with `fixture_lib:TwoPort:schematic` and a sweep that matches the plain-text fixture. Call it with the bundled Python and a new directory path. The design exposes parameter `R` on `Rseries`. In this fixture, the expected `S21` changes from `2/3` to `4/7` when changing 50 to 75 ohms.

## A user-selected GUI

Run the same official API inside the intended ADS GUI through its Python console or an add-on qualified for the build. The helper exposes `execute(...)` for use from in-process Python and requires the requested workspace to match the active one. Use the add-on's own read or guarded edit API when it manages transactions or read-only execution.

Check that two independent calls return the same session identifier and PID. In each call confirm the requested workspace and cellview. First inspect a known value, then change it and confirm it by a separate read. A standalone process that opens the same workspace path has its own design state.

If selecting an add-on, validate registration and its live execution against the exact installed build. Keep a new add-on evaluation in a scratch environment until it passes. A product selection dialog can prevent a GUI from reaching its add-on startup.

### ADS 2025 base build (610)

The [ADSmcp source revision](https://github.com/86ying86/ads-mcp24-27-/tree/6e9048fd088e7df28f2893e85ca73a65084468d0) worked in an isolated ADS 2025 GUI using its Unix socket transport after applying [adsmcp-610-qt.patch](../assets/adsmcp-610-qt.patch). The patch enables the add-on's existing Qt timer on 610 so its worker threads can run while ADS is idle. ADS SDK operations still execute on the GUI thread. Apply it only against the matching source, or use an upstream revision that already handles 610.

The patch includes context from ADSmcp. See its [MIT license and copyright notice](../assets/adsmcp-LICENSE.txt).

```bash
git clone https://github.com/86ying86/ads-mcp24-27-.git adsmcp
git -C adsmcp switch --detach 6e9048fd088e7df28f2893e85ca73a65084468d0
git -C adsmcp apply --check "$skill_dir/assets/adsmcp-610-qt.patch"
git -C adsmcp apply "$skill_dir/assets/adsmcp-610-qt.patch"
```

Use the source project's installation procedure. Follow its source-build instructions for the MCP binary and pass it to `setup_runtime.py --binary`. Prepare the checkout on the client and transfer it if the ADS host lacks Git. Use a private profile and Unix transport on Linux. Finish product selection and load the add-on before testing. Select the registered PID with `list_sessions` and `connect_session`, then inspect `workspace_summary` and confirm `execute_python` returns the intended workspace and result. The source's registered add-on and Python worker can also be verified independently of its MCP front-end. Keep the provider and credentials on the ADS host. [ADSmcp installation](https://github.com/86ying86/ads-mcp24-27-/blob/6e9048fd088e7df28f2893e85ca73a65084468d0/docs/INSTALLATION.md)

For each write through `execute_python`, call the helper inside the selected GUI with the previous value, for example:

```python
from runpy import run_path

execute = run_path("/path/to/design.py")["execute"]
result = execute(workspace, cellview, "set", instance="Rseries",
                 parameter="R", expect="50 Ohm", value="75 Ohm")
print(result)
```
