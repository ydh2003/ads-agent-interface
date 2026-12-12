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

## Local candidate: fixture regression and multidimensional vectors

For 2017.01 `470.update0.2`, run `python3 "$h/legacy_sp.py" series BEFORE AFTER` on the two fresh run directories. The verifier binds the exact dsdump bytes to the new status records and checks all four complex S entries at 1, 1.5 and 2 GHz, with 50-ohm ports and series resistance 50 then 75 ohms. Use `workspace` instead of `series` only for the vendor frequency-dependent four-port resistor example with **Term1.Z** changed from 50 to 75 ohms, the first resistance fixed at 5 ohms and the other at 5 × 5 GHz / frequency ohms. Its 24-point sweep includes the final 10 GHz endpoint. These are separate fixtures. Neither parser is for arbitrary datasets. Recheck the original `.ds` via `collect` on the host. A new run also binds the text dump hash. Old receipts have no text-digest guarantee.

For edits use a fresh workspace copy, independently verify the live library location and give `--verified-library`. Different or ambiguous explicit `writePath` assignments, linked definitions and nonlocal, indirect or shared `cell/schematic/sch.oa` are refused. Encoded OA names requiring another physical path are unsupported for these writes. This is not a full library resolver: audit includes before calling it. Keep the previous version for rollback in a separate folder; never replace a loaded Relay in place.

For the ADS 2025 SDK, `"$ADS_PYTHON" "$h/dataset.py" run.ds --sha256 "$digest" --grid --block "$block" --vector output --vector freq` retains named independent coordinate tuples plus separate real and imaginary components. Omit `--grid` for the previous one-axis contract. A grid is not a claim of rectangular coverage: explicitly verify required coordinates, units, harmonic indices and solver log against the chosen circuit. Numeric axes and vectors only; no interpolation, silent pivot or baseline realignment.
