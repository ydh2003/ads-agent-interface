# Qualification status

## Local implementation

```text
VERSION=1.0.0a1
PYTHON_SYNTAX_3_6=PASS
UNIT_TESTS=PASS
CLI_HELP=PASS
RUNTIME_THIRD_PARTY_DEPENDENCIES=NONE
```

## Real ADS qualification

```text
RUN_JOB_REMOTE_QUALIFICATION=NOT_RUN_FOR_MIGRATED_REPOSITORY
SIMULATION_LIFECYCLE_REMOTE_QUALIFICATION=NOT_RUN_FOR_MIGRATED_REPOSITORY
PRODUCTION_READY=false
```

Before release, record the exact Linux distribution, architecture, Python
version, ADS version, GEMX library SHA-256, commands, exit codes, raw job
result, ADS identity before/after, and cleanup evidence for the migrated
repository build.

The [ADS Skill validation record](ADS_AGENT_WORKFLOW_VALIDATION.md) covers
native batch, Python and GUI workflow checks. It includes a read-only v1
GEMX workspace check. Full v1 job and simulation-lifecycle qualification
for a release candidate remains open.

## Clean-source acceptance procedure

Run this plan only after the candidate documentation and source are committed.
Use a new directory outside the development checkout and test the exact commit
or release tag that will be delivered:

1. Obtain the candidate through the intended delivery method: clone the
   repository or extract the source archive.
2. Confirm the version, commit or tag, file list, and absence of personal paths,
   credentials, logs, generated output, and development-only material.
3. Use the recommended offline path first: set `PYTHONPATH=$PWD/src`, run the
   full unit suite, and run `python3 -m ads_bridge_lite --help`.
4. Confirm every README relative link and example path resolves from the clean
   copy.
5. If pip installation is offered at the delivery site, test it separately in
   a new virtual environment with `--no-build-isolation`. A pip failure must
   not invalidate the direct-source mode.
6. Record the operating system, Python version, exact commands, exit codes, and
   candidate commit or tag.

Passing this plan proves that the delivered source is complete and
self-consistent. It does not prove ADS/GEMX compatibility.

## Planned real ADS server qualification

Status: `NOT_RUN_FOR_MIGRATED_REPOSITORY`

Use the same candidate commit or tag that passed clean-source acceptance:

1. Record the Linux distribution, architecture, Python version, ADS release,
   ADS owner, and `libgemx_nvt.so` SHA-256.
2. Run the recommended direct-source mode without network access or pip.
3. Perform read-only `inspect` and require exactly one ADS instance and a
   supported GEMX hash.
4. Execute one minimal `run-job` qualification and preserve the raw
   nonce/STATUS/END result and ADS identity before/after.
5. In a separate run, qualify simulator discovery, fresh result evidence,
   official `dsdump`, `de_release_simulator()`, and exact simulator exit.
6. Verify timeout and failure paths do not start, stop, restart, or kill ADS.
7. Record cleanup evidence and update the status fields above from the captured
   evidence only.
