# ADS Agent Interface

**Ask an agent to change a Keysight ADS schematic, run a fresh simulation and show what changed in the data.** Work over SSH on Linux. Saved designs and netlists do not need a running ADS GUI.

English · [简体中文](README.zh-CN.md)　|　[Quick start](#quick-start) · [Agent skill](skills/ads/SKILL.md) · [Validation](docs/ADS_AGENT_WORKFLOW_VALIDATION.md) · [MIT](LICENSE)

![A series resistor between two 50 ohm ports. Raising R from 50 to 75 ohms lowers the magnitude of S21 from 0.667 to 0.571 at all three frequencies.](docs/images/two-port.svg)

## What changed when the resistor changed?

> `$ads` Work on a copy of TwoPort. Check that Rseries is 50 Ω, change it to 75 Ω, reopen the design and compare S21 against the original at 1, 1.5 and 2 GHz.

On ADS 2025 build 610, the agent saved and reopened the schematic, generated both netlists and read the native `.ds` files. **S21 fell from 2/3 to 4/7** at all three frequencies. You can check the result by hand: for a series resistance R between two 50 Ω ports, `S21 = 100 / (100 + R)` with R in ohms.

| What can go wrong? | What the helpers check |
|---|---|
| A copied workspace still points to the original library. | Resolve the physical library before writing. External writes need explicit approval for that exact path. |
| Another edit made the plan stale. | Check every expected value before applying the group, then read the values back. |
| Yesterday's dataset looks like a new result. | Use a new run directory, reject existing datasets and record input and output hashes. |
| Two sweeps look alike but use different grids. | Compare complex vectors on identical axes and check available port metadata. No silent interpolation. |

## Quick start

**With an agent:** copy the whole [skills/ads](skills/ads) folder into your client's skills directory. Give it your SSH alias, [private ADS profile](skills/ads/references/profiles.md) and a working copy. The native workflows do not require the legacy bridge.

**From a terminal:** try the [two-port netlist](skills/ads/assets/two-port.net) without a PDK. Run from the checkout root on a licensed Linux ADS host. Replace the profile path; the final command needs the matching ADS 2025 Python SDK.

```bash
source /path/to/ads-profile.sh
h="$PWD/skills/ads/scripts"
lab=$(mktemp -d)
python3 "$h/solve_netlist.py" doctor
python3 "$h/solve_netlist.py" --source "$PWD/skills/ads/assets" \
  --run-dir "$lab/base" --netlist two-port.net --expect-dataset two-port.net.ds
python3 "$h/solve_netlist.py" collect --run-dir "$lab/base"
"$ADS_PYTHON" "$h/dataset.py" "$lab/base/two-port.net.ds" \
  --block SP1.SP --vector 'S[2,1]'
```

Expect three real values near **0.6667** with zero imaginary part. `doctor` detects tools, not a license. `--expect-dataset` checks the name ADS produces; it does not rename the output. Use trusted netlists only.

## Choose your workflow

| Task | Start here |
|---|---|
| Solve a netlist or inspect a run after disconnecting | [Native batch and dsdump](skills/ads/references/batch.md) · tested on 2017.01, 2020 Update 2 and 2025 |
| Edit a saved schematic or compare datasets | [Headless Python](skills/ads/references/python.md#run-without-an-x11-server) · [Plan, apply and compare](skills/ads/references/operations.md) |
| Work in a particular open GUI | [2025 add-on](skills/ads/references/python.md) · [2017 Relay](skills/ads/references/ads2017-workspace.md) · [2020 direct AEL](skills/ads/references/legacy-ael.md) |
| Prepare an EM network for circuit simulation | Companion [HFSS Agent Skill](https://github.com/ydh2003/hfss-agent-skill) for simulation and Touchstone checks |

**ADS Bridge Lite 1.0.0a2** · GUI transports are build-specific and require separate setup. For legacy use, keep the full checkout and follow the [bridge guide](docs/AGENT_USAGE.md). A GUI observation is not proof of solver success. Update checks are opt-in.

[Compatibility](docs/COMPATIBILITY.md) · [Qualification limits](docs/QUALIFICATION.md) · [Job contract](docs/JOB_CONTRACT.md) · [中文开发文档](docs/developer/zh-CN/README.md)

Run the offline tests with `PYTHONPATH=src python3 -B -m unittest discover -s tests`.

## Candidate notes: repeatable legacy checks

The opt-in 2017.01 workflow was repeated on `470.update0.2`. The two-terminal-pair fixture and the existing four-port example change **different** parameters. The new [guarded operations](skills/ads/references/operations.md) show the two independent checks. Both use a new directory and a digest-bound dump. An ambiguous write path, shared schematic, stale value or existing dataset blocks the affected operation. On 2025 build 610, use `dataset.py --grid` for named multidimensional axes. This is a local source candidate, not another package release. Install the complete Skill folder and keep the previous checkout for rollback.
