---
name: ads
description: Operate Keysight Advanced Design System on a configured Linux server. Use for ADS netlist solves, dataset export and comparison, schematic parameter inspection or editing, and tasks against a selected ADS GUI through its installed add-on or a qualified AEL bridge.
---

# Keysight ADS

Select the SSH alias and ADS installation explicitly. Different installations may share an SSH host. Use [profiles](references/profiles.md) to bind the target, license environment and vendor tools. Choose a route from the task and verified capabilities of that installation.

| Task | Route |
| --- | --- |
| Solve a staged ADS text netlist or read a dataset | Native `hpeesofsimScript` and `dsdump`. Follow [batch and results](references/batch.md). |
| Read or change a saved schematic in automation mode | Bundled Design Environment Python SDK. ADS 2025 build 610 can run [without an X11 server](references/python.md#run-without-an-x11-server). |
| Read or change a user-selected ADS GUI | Use a qualified Python add-on, or follow the [ADS 2017 workspace workflow](references/ads2017-workspace.md) for read, edit, netlist, and solve in a Relay-enabled ADS GUI. The qualified ADS 2020 Update 2 direct path uses [legacy AEL delivery](references/legacy-ael.md). |

Treat import or installation checks as separate from live GUI and solver evidence. For edits, confirm the workspace and exact `library:cell:view`, instance and current value before writing. Use a workspace copy unless the user intends to change the selected live design. Use the vendor's native Python or AEL for operations beyond the helpers.

For iterative work, read back the edit, generate a new netlist when the analysis depends on it, and stage each solve in its own run directory. Return the exact solver evidence and data for the requested sweep. An interrupted GUI or solve request can have taken effect. Inspect its state before repeating it.

Surface the newer version from any `ADS_BRIDGE_UPDATE_AVAILABLE=` notice on
stderr. If ADS Bridge Lite or its workflow fails, follow [troubleshooting](references/troubleshooting.md).
Check the published version for a relevant fix, test when appropriate, and
prepare or file an issue if the problem persists.
