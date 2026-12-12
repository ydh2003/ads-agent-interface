# Guarded operations (1.0.0a2)

Use the matching Linux profile. Set `h` to the absolute scripts directory. Copy all scripts and assets together. `python3 "$h/solve_netlist.py" doctor` detects executables; it does not start ADS or test licenses. Use trusted private staging directories and scripts only.

## ADS 2025 build 610

```bash
sdk=("$ADS_PYTHON" "$h/design.py" --headless --workspace "$copy" --cellview "$cellview")
"${sdk[@]}" inspect
"${sdk[@]}" plan --edits "$plan"
"${sdk[@]}" apply --edits "$plan"
"${sdk[@]}" netlist --output "$inputs/circuit.net"
```

Example plan for the generated TwoPort schematic:

```json
[{"instance":"Rseries","parameter":"R","expect":"50 Ohm","value":"75 Ohm"}]
```

Every old value must match before the transaction. Duplicate edits are rejected. Verify all values after callbacks, commit once and save. A save error does not undo an in-memory commit. Standalone writes reopen the workspace; GUI writes leave the GUI open. `saved` is not independent verification; inspect `reopened` or re-read separately. Check for unrelated unsaved edits before saving. The helper checks the resolved library before writable open and again against the design. For a deliberately external library only, put `--allow-library "$exact_path"` before the action. Do not grant a parent directory. Library checks cannot guarantee physical independence of linked files inside a library; inspect copies and avoid hard links.

## Native batch and results

```bash
python3 "$h/solve_netlist.py" --source "$inputs" --run-dir "$new_run" \
  --netlist circuit.net --expect-dataset TwoPort.ds
python3 "$h/solve_netlist.py" status --run-dir "$new_run"
python3 "$h/solve_netlist.py" collect --run-dir "$new_run"
"$ADS_PYTHON" "$h/dataset.py" "$new_run/TwoPort.ds"
"$ADS_PYTHON" "$h/dataset.py" "$new_run/TwoPort.ds" --block SP1.SP
"$ADS_PYTHON" "$h/dataset.py" "$new_run/TwoPort.ds" --block SP1.SP --vector 'S[2,1]' \
  --baseline "$previous/TwoPort.ds" --output "$report"
```

`--source` creates a new run directory, copies the netlist and each relative `--input` file. Do not include .ds, symlinks or private keys. For pre-staged workflows omit `--source` only in a new directory. An existing .ds under any name blocks solving. `--dataset` remains an alias: ADS decides the real name. See `.ads-run/status.json` for actual candidates, input hashes and attempt state. Check vendor macros and absolute output directives manually: this is not a sandbox. `collect` rechecks the exported binary digest. A running state after disconnect is not proof of progress or termination.

Use repeated `--vector` for single-axis numeric sweeps and `--sha256` to pin the input. Compare only like units, port definitions and analysis setups. The reader requires identical axes and available port metadata, returns real/imaginary pairs and complex-error statistics, and never interpolates. For unsupported multidimensional data or missing SDK use the native [batch instructions](batch.md) instead. Do not compare large-signal results without checking the harmonic and mixing indices, bias and power conventions.
