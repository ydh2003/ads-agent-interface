# ADS Skill validation

The [ADS Skill](../skills/ads/SKILL.md) uses the configured installation and
task to select native batch, official Design Environment Python, or an
existing GUI transport. The examples use built-in components. Site profiles,
license configuration, and raw logs belong outside the repository.

## Batch solve and dataset export

The Skill's batch helper was exercised on Linux with three solver builds on
2026-12-09. Each run created a fresh dataset, exported it with the corresponding
installation's `dsdump`, and recorded the input and output digests.

| Solver build | Test |
| --- | --- |
| `470.update0.2` (2017) | 1, 1.5 and 2 GHz, real S11 = 1/3 and S21 = 2/3 |
| `512.update2.0` (2020 Update 2) | Same three-point result |
| `610.shp` (2025) | Same three-point result |

The 2020 installation needed its site's license environment. A failed license
checkout could leave a partial dataset. The helper requires a successful solve
before exporting and refuses to reuse an existing result path.

## Official Python and GUI

The bundled ADS 2025 `610.shp` Python was used to create a schematic, read
50 ohms, reject an incorrect expected value, set 75 ohms, reopen the workspace
to verify the saved edit, and generate both netlists. The solver verified
that S21 changed from 2/3 to 4/7 at all three sweep points.

The ADS Agent Bridge package `0.6.0a1` could register an add-on, but GUI
loading stopped because this ADS build lacks `add_main_popup_callback`.
The pinned ADSmcp source successfully registered through its Unix transport.
Its initial session calls timed out. The
[610 compatibility patch](../skills/ads/assets/adsmcp-610-qt.patch) enabled
its existing Qt timer and then three independent worker calls read 50 ohms,
set 75 ohms and read it back in the same ADS GUI. A follow-up run applied the
committed patch, opened the target schematic window, verified execution on
the GUI thread, extracted the edited netlist, and solved it to a new dataset
with S21 = 4/7. The Rust MCP front-end was outside this worker-level acceptance.

## Legacy GUI

The v1 direct GEMX CLI read the selected workspace in a qualified ADS 2020
Update 2 portmapper session.

A separate development checkout bootstrapped a Relay in disposable GUI
sessions on ADS 2017 and ADS 2020 Update 2. Both delivered a nonce check, created a
resistor schematic, and separately read, edited, and verified its generated
netlist at 50 and 75 ohms in the same process. Opening the new workspace
changed the GUI's working directory, so the test checked the completed
setup result and rebound its identity before issuing the edit. On both legacy
builds the acceptance used the exported resistor in a two-port test netlist and
solved it with that build's native CLI. The new datasets had S21 = 4/7.

Validation used one isolated GUI at a time.
