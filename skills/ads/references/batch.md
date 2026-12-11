# Solve a staged netlist and read the dataset

With the selected site profile active on Linux, stage a text ADS netlist and any relative model/dependency files in a new directory. Check the include paths and intended analysis. When only a schematic or historical dataset is available, generate the netlist with that release of ADS before a fresh solve.

Copy [solve_netlist.py](../scripts/solve_netlist.py) to the ADS host and run with Python 3.6 or newer. The expected dataset name depends on the input netlist and its options. Specify the known output path relative to the staged directory. The bundled two-port netlist writes `two-port.net.ds` when run as shown.

The ADS 2017.01 batch solver and dataset exporter were verified with both
`DISPLAY` and `XAUTHORITY` unset. Use a staged netlist for work that needs
to run without an X11 server.

```bash
source "$profile"
python3 "$helpers/solve_netlist.py" --run-dir "$run_dir" \
  --netlist two-port.net --dataset two-port.net.ds
```

The helper calls the selected installation's `hpeesofsimScript` and `dsdump`. It reserves `.ads-run/` for the attempt and records solver stdout/stderr, export stderr, input/output SHA-256, and status in `status.json`. An `exported` record means the solver and reader exited successfully and a new dataset was exported. Check sweep, variables, units, convergence and expected values against the task. A failed solver can create a partial dataset. To reuse a prior result, export it with `dsdump` and describe it as an existing result.

Use a persistent shell, supervisor or scheduler for long jobs. Inspect the logs and process state after disconnection. The helper deliberately requires a new directory for a separate attempt.

## Known-value example

Stage [two-port.net](../assets/two-port.net) for a built-in 50-ohm series resistor between two 50-ohm ports. The three requested frequencies are 1, 1.5 and 2 GHz. In the `SP1.SP` vectorset, expect `S[1,1] = 1/3` and `S[2,1] = 2/3` with zero imaginary parts. This fixture uses the built-in simulator components and has no PDK dependencies.
