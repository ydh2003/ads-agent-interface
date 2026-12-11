# Compatibility

The direct GEMX backend uses the qualified ADS 2020 Update 2 library hash. The
[ADS 2017 workspace workflow](../skills/ads/references/ads2017-workspace.md)
uses the ADS-resident menu Relay and the native solver on the ADS host.

## Direct GEMX target

```text
Server operating system: Linux
Server architecture: x86_64, 64-bit pointers
Server Python: Python 3.6.8 initial target
ADS release: ADS 2020 Update 2
ADS process name: hpeesofde
Simulator process name: hpeesofsim
ADS instances per selected user: exactly one
Request model: serial
Runtime Python dependencies: standard library only
External timeout: GNU/coreutils timeout
Dataset export: ADS dsdump, path configurable by --dsdump
```

The currently accepted `libgemx_nvt.so` SHA-256 is stored in the ADS 2020
backend. A hash mismatch is a compatibility failure and must not be bypassed.

## Server requirements

The CLI must run as the same operating-system user that owns the ADS process,
in the same PID namespace. It must be able to read:

```text
/proc/<pid>/status
/proc/<pid>/cmdline
/proc/<pid>/stat
/proc/<pid>/cwd
/proc/<pid>/maps
/proc/<pid>/environ
```

The target ADS command line must contain `-portmapper`, and the mapped GEMX
library and ADS loader directories must be readable.

## ADS 2017 Relay requirements

Use ADS 2017.01 on Linux and run as the GUI owner's OS account. The ADS Main
window must expose the bootstrap's **ADS Bridge** menu. AT-SPI requires
`gdbus` and an ADS process registered on its desktop accessibility bus.
The X11 trigger requires an unlocked desktop plus `xwininfo`, `xprop`,
`libX11.so.6`, and `libXtst.so.6`. The CLI binds to the runtime directory,
process ID and process start time. The workspace helper also checks the ADS
installation, workspace, and schematic before submitting an edit.

## Runtime directory

Use an ASCII runtime path for the initial release, for example:

```text
/home/<ads-user>/ads-bridge-lite-runtime
```

The runtime directory must be writable by both the CLI and AEL running inside
ADS. A local filesystem is preferred until advisory locking and metadata
visibility have been qualified on the site's network filesystem.

## Local computer

Windows, macOS, and Linux may be used to author AEL files, compute SHA-256,
transfer files, run unit tests, and invoke the server through SSH. The GEMX
transport itself is Linux-only.

The local project does not need to import the bridge as an SDK. Its stable
integration boundary is the remote CLI command, exit code, stdout/stderr, job
file, and result contract.

## Python support policy

The source passes Python 3.6 syntax parsing and uses no third-party runtime
dependencies. A Python version is supported only after the complete local
suite and server qualification have passed on that exact version.

Do not interpret `python_requires >=3.6` as evidence that every future Python
release has been dynamically qualified.

## Adding another ADS version

Do not weaken the existing library hash or reuse ABI offsets for an unknown
binary. Add a separate backend containing the qualified symbols, message
layout, offsets, hashes, and evidence for the new ADS build.
