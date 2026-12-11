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

## Existing workspace on ADS 2017.01

On 2026-12-10 the public Relay workflow was exercised on ADS 2017.01
`470.update0.2` and Python 3.6.8. The test used an isolated X11 instance, a
startup menu hook, and a writable copy of the vendor's existing
`FreqDependentRLCs` example workspace.

1. Opened `resistor_freq:schematic`, extracted its complete baseline netlist,
   ran its existing 1–10 GHz S-parameter sweep, and exported `resistor_freq.ds`.
2. Attempted an edit with an incorrect expected value. The job rejected it and
   the saved schematic file hash remained identical.
3. Changed port `Term1.Z` from `50 Ohm` to `75 Ohm`, saved the schematic, and
   confirmed its file hash changed. A separate job in the same ADS process
   read back `75 Ohm`.
4. The generated netlist contained `Z=75 Ohm` for `Term1`. The selected
   installation's `hpeesofsimScript` and `dsdump` both exited successfully.
   The new dataset hash differed from the baseline and both exports contained
   the `SP1.SP` vectorset.

The [workspace workflow](../skills/ads/references/ads2017-workspace.md)
documents the required library access and dependency staging for other designs.

## Submit while a schematic window is active

On 2026-12-11, ADS 2017.01 `470.update0.2` ran in an isolated Xvfb
display with Metacity 2.34.13. With `disable-workarounds=true` and
`raise-on-click=false`, a maximized `resistor_freq` schematic covered the
Main menu. Commit `5bec344` returned `ADS Bridge menu popup did not appear`
with the schematic in front. The request file was cleared and the AEL result
file was empty. Submitting the same calculation with Main in front returned
`42`. [GitHub issue #1](https://github.com/ydh2003/ads-agent-interface/issues/1)

With the X11 fallback fix, two consecutive jobs started with the schematic in front
returned `42` with matching nonces and unchanged ADS process identity.
The schematic regained focus after each job. The same checks passed with
default Metacity settings and with Mutter 3.28.3. A separate Xvfb run without
a window manager verified that relay jobs still complete with the schematic
open.

The same ADS build was exercised through the CLI with the `resistor_freq`
schematic in front. The ADS GUI was already running when the desktop AT-SPI
service first registered with screen-reader support enabled. Automatic
selection and explicit `--relay-trigger atspi` each returned `42` with the
expected nonce and unchanged ADS process identity. The sender discovered the
bus from the target ADS process, with its own display and D-Bus environment
unset. Connection tracing recorded no X11 connection from the sender and
the schematic kept focus throughout both jobs.

The workspace helper also read back `Term1.Z = 50 Ohm` over AT-SPI and
forwarded a version notice from a simulated published tag to stderr. On a
session with the ADS PID absent from AT-SPI, explicit AT-SPI selection reported
the missing registration before submission. Automatic selection completed
through X11 and restored the schematic's focus. All 52 unit tests passed on
Linux with Python 3.6.8.

## Solve and edit without an X11 server

On 2026-12-11, ADS 2017.01 `470.update0.2` solved the two-port fixture and
exported the dataset with `DISPLAY` and `XAUTHORITY` unset. The expected
three sweep points had real S11 = 1/3 and S21 = 2/3. In the same build,
`ads -m` failed to connect to a display, and the Qt offscreen launch
crashed before the startup AEL wrote its marker.

The Linux ADS 2025 `610.shp` SDK import requires a nonempty `DISPLAY`.
With the bundled Qt offscreen plugin and an invalid display address,
a standalone SDK process read 50 ohms, saved 75 ohms, reopened the
workspace to confirm it, and generated the netlist with `design.py --headless`.
Connect tracing found no X11 connection during fixture creation or the SDK
operations. The native solver and exporter succeeded, with real S21 = 4/7
at 1, 1.5 and 2 GHz. [Standalone schematic workflow](../skills/ads/references/python.md#run-without-an-x11-server)
