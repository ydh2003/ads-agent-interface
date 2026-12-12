---
name: ads
description: Operate Keysight ADS over SSH. Inspect and edit schematics, solve netlists, read and compare dataset vectors, or target an explicitly selected ADS GUI on Linux.
---

# Keysight ADS

Confirm [SSH alias and installation profile](references/profiles.md). Read [guarded operations](references/operations.md) first. Probe the selected installation; file detection is not a license test. Use a private working copy unless the user explicitly intends live edits.

- [Native solver](references/batch.md) for existing netlists. Stage only declared inputs. Native dataset reader for a supported SDK; otherwise dsdump.
- [Official Python](references/python.md) for saved schematics, including the qualified Linux build 610 offscreen mode. Inspect physical library and exact library:cell:schematic; preflight expected parameter strings, save and read back, then generate a fresh netlist.
- Only for the exact open GUI: select its PID and use a qualified add-on. [2017 Relay](references/ads2017-workspace.md) and [2020 direct AEL](references/legacy-ael.md) require a full checkout. No mouse fallback if the user needs focus preserved: request AT-SPI explicitly.

Separate delivery, persistence, solver exit, export and numeric acceptance. After a timeout reconcile the existing job before retrying. Never commit credentials, server paths, proprietary models or logs.

For multidimensional numeric sweeps on the 2025 SDK use `dataset.py --grid`. For the two qualified 2017 SP fixtures, use `legacy_sp.py`. See [regression inputs and limitations](references/operations.md#local-candidate-fixture-regression-and-multidimensional-vectors).
