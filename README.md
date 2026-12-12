# ADS Agent Interface · ADS Bridge Lite 1.0.0a2

A Linux ADS Skill for design editing, native circuit simulation and dataset analysis, with an optional short-lived legacy GUI bridge. This alpha is distributed as source. Use your own licensed installation, profile and SSH alias.

## Choose the smallest installation

- **Standalone Skill:** copy the complete [skills/ads](skills/ads) folder into your agent's skills directory. Follow [profiles](skills/ads/references/profiles.md). Native netlists need `hpeesofsimScript` and `dsdump`; the SDK helpers need the matching vendor Python. No GUI bridge for these workflows.
- **Exact ADS 2025 GUI:** [qualified Python add-on](skills/ads/references/python.md) separately installed. Worker-level tests do not qualify its entire MCP front end.
- **Legacy GUI:** keep this full checkout on the ADS host, set `PYTHONPATH="$PWD/src"` and read the [bridge guide](docs/AGENT_USAGE.md). Copying only the Skill does not install the bridge, hooks or CLI.

| Task | Entry point |
|---|---|
| Solve staged text netlists (2017.01, 2020 Update 2, 2025) | [Native batch](skills/ads/references/batch.md) |
| Inspect, plan, edit and netlist an ADS 2025 build 610 schematic without an X server | [Headless SDK](skills/ads/references/python.md#run-without-an-x11-server) and [guarded operations](skills/ads/references/operations.md) |
| Read finite complex vectors and compare two sweeps | [Dataset helper](skills/ads/references/operations.md) |
| ADS 2017.01 in-process commands | [AT-SPI and X11 Relay](skills/ads/references/ads2017-workspace.md#select-the-relay-trigger) |
| ADS 2020 Update 2 in-process commands | [Direct AEL](skills/ads/references/legacy-ael.md), qualified GEMX hash and external timeout required |

## Quick start on the ADS host

```bash
source "$profile"
h="$PWD/skills/ads/scripts"
python3 "$h/solve_netlist.py" doctor
python3 "$h/solve_netlist.py" --source "$PWD/skills/ads/assets" --run-dir "$new_run" \
  --netlist two-port.net --expect-dataset two-port.net.ds
python3 "$h/solve_netlist.py" collect --run-dir "$new_run"
```

Use an absolute, unused directory. A dataset filename is an expectation, not a solver output override. Inspect the actual analysis, sweep, units and convergence. Use trusted netlists only. Read [release behavior](skills/ads/references/operations.md) before upgrading: writes to external libraries are guarded, legacy `set` needs an explicitly verified library and `wait-simulation` reports observations, not success. `inspect` and `run-job` are offline by default. Use `python3 -m ads_bridge_lite check-update --json` explicitly or opt in with `ADS_BRIDGE_LITE_UPDATE_CHECK=1`.

```bash
export PYTHONPATH="$PWD/src"
python3 -B -m unittest discover -s tests
python3 -m ads_bridge_lite --help
```

[Validation by build](docs/ADS_AGENT_WORKFLOW_VALIDATION.md) · [Compatibility](docs/COMPATIBILITY.md) · [Qualification limits](docs/QUALIFICATION.md) · [Job contract](docs/JOB_CONTRACT.md) · [Developer notes](docs/developer/zh-CN/README.md) · [MIT license](LICENSE)
