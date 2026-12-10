# Why ADS Bridge Lite Is Necessary

## The missing boundary

Keysight ADS contains an AEL interpreter and rich design APIs inside the ADS
process. External automation, however, needs a reliable way to execute a
complete AEL task inside the user's already-running GUI session.

The problem is not how to describe a design operation in AEL. The problem is
how to transport that AEL into the correct live ADS process and prove what
happened without changing or replacing the session.

## Why writing an AEL file is insufficient

An external program can create `job.ael`, but the file is passive. ADS must be
instructed to evaluate:

```ael
load("/absolute/path/to/job.ael");
```

That evaluation must occur in the intended ADS process, with its current
workspace, design context, AEL state, display, licenses, and open data.

## Why starting another ADS process is unsafe

A newly launched ADS process is not equivalent to the user's current session.
It may:

- open another workspace or no workspace at all;
- consume another license;
- conflict with design locks;
- use a different display or environment;
- lose the current session's AEL and design state;
- make result ownership ambiguous.

ADS Bridge Lite therefore attaches only to one existing ADS process and never
starts, stops, restarts, or kills ADS.

## Why GUI automation is not the transport

Mouse, keyboard, and window automation depend on focus, geometry, display
availability, modal dialogs, latency, and release-specific menus. Those
conditions are difficult to reproduce and difficult to audit. GUI automation
may still be useful for observation, but it is not a stable command transport
for unattended engineering workflows.

## Why GEMX requires qualification

The bridge uses an internal GEMX route to submit one AEL command. This route is
not treated as a version-neutral Python SDK. Its behavior depends on details
such as:

- exported and C++-mangled symbols;
- message layout and pointer offsets;
- library-internal addresses;
- service discovery and status conventions;
- the exact `libgemx_nvt.so` binary.

For this reason, the ADS 2020 backend accepts only an explicitly qualified
library SHA-256. A different ADS build must receive a separate backend and
qualification; the existing ABI must not be guessed or silently reused.

## Why GEMX DONE is not enough

A GEMX type-8 `DONE` message is transport evidence. It shows that the submitted
command reached the terminal transport path and that the payload was echoed.
It does not independently prove that:

- the AEL file parsed successfully;
- every AEL operation completed;
- the intended workspace or cell was changed;
- a simulation converged;
- the result belongs to the current request.

Each AEL job therefore writes a file containing a current nonce, exactly one
final `STATUS`, and a matching `END`. Application success requires both layers:

```text
GEMX DONE + command echo
AND
current NONCE + STATUS + matching END
```

## Why the project is intentionally small

Earlier designs explored a resident bridge server, Helper/Controller services,
callbacks, and multiple return channels. Those designs introduced additional
registration, discoverability, endpoint ownership, loader, cleanup, and
cross-version problems. They also made it easier to confuse transport success
with application success.

An independent demonstration established a smaller complete loop:

```text
complete AEL file
  -> one load("job.ael") command
  -> GEMX DONE
  -> nonce/STATUS/END result file
  -> ADS identity revalidation
```

ADS Bridge Lite v1 implements that loop as a short-lived, serial CLI. The
caller owns AEL authoring, design intent, and interpretation. The bridge owns
only safe, verifiable transport to the existing ADS session.

## Resulting design principles

- Attach to one existing ADS process; never launch ADS implicitly.
- Keep ADS-version-specific ABI details inside `backends/`.
- Transport one complete raw AEL file instead of inventing a schematic DSL.
- Use local files, fixed runtime paths, and SHA-256 verification.
- Treat DONE as transport evidence, not application success.
- Require nonce, one final status, and matching end markers.
- Revalidate the ADS identity before and after each job.
- Use an external timeout that may terminate only the short-lived CLI.
- Add compatibility through qualified backends, not dynamic ABI guessing.
