# V1 AEL Job Contract

ADS Bridge Lite transports but does not generate or interpret schematic and
simulation intent. The caller authors one complete AEL file and supplies:

```text
a unique AEL symbol prefix
a unique nonce
the fixed result-file path
the current phase
a whole-job on_error handler
```

See [`../examples/job_template.ael.in`](../examples/job_template.ael.in). The
template demonstrates the file-return path and the five-argument `on_error`
shape proven by prior ADS execution. It is not a general schematic DSL.

## Required terminal result

Success:

```text
NONCE=<nonce>
STATUS=OK
END=<nonce>
```

Failure:

```text
NONCE=<nonce>
STATUS=ERROR
ERROR_CODE=<raw optional>
ERROR_CLASS=<raw optional>
ERROR_OP=<raw optional>
SOURCE_FILE=<raw optional>
SOURCE_LINE=<raw optional>
END=<nonce>
```

The bridge requires exactly one final `STATUS=OK|ERROR`. It preserves every
field and does not interpret application-specific error values.

If a syntax or load failure occurs before the job installs its handler, the
result may not contain a matching `END`. In that case the CLI returns an
incomplete-result error. A GEMX `DONE` message must not be treated as success.

## Nonce rules

The nonce must match:

```text
[A-Za-z0-9._-]+
```

Use a fresh nonce for every request. A result containing only an older nonce
is stale and invalid.

## Symbol rules

The ADS session is long-lived while the CLI is short-lived. Top-level AEL
`decl` and `defun` symbols may remain after repeated `load(...)` calls.
Therefore every job should use a unique prefix, for example:

```text
ads_job_<sanitized_nonce>_<symbol>
```

Symbol naming belongs to caller-side job authoring and is not part of the
transport semantics.

## Result ownership

The fixed result file is:

```text
<runtime-dir>/result.txt
```

Before sending a job, the bridge clears the previous contents. A valid result
must contain the current nonce, one final status, and a matching end marker.

## Optional fields

Jobs may add fields such as:

```text
PHASE=<phase>
RESULT=<raw value>
DATASET=<name>
NETLIST=<path>
```

The bridge returns these fields verbatim. Their meaning and validation belong
to the caller.
