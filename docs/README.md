# Documentation

ADS Bridge Lite keeps user-facing contracts in English and developer guidance
in Chinese.

## User documentation — English

- [`../README.md`](../README.md): introduction, quick start, safety, and exits
- [`AGENT_USAGE.md`](AGENT_USAGE.md): complete operational workflow
- [`JOB_CONTRACT.md`](JOB_CONTRACT.md): required AEL result format
- [`COMPATIBILITY.md`](COMPATIBILITY.md): supported server and Python boundary
- [`QUALIFICATION.md`](QUALIFICATION.md): current evidence and readiness status
- [`ADS_AGENT_WORKFLOW_VALIDATION.md`](ADS_AGENT_WORKFLOW_VALIDATION.md): tested ADS Skill workflows and GUI routes
- [`TECHNICAL_RATIONALE.md`](TECHNICAL_RATIONALE.md): why a bridge is required

The English documents define the public CLI, compatibility, result, and safety
contracts. Automation should rely on those documents rather than developer
notes.

## Developer documentation — Chinese

- [`developer/zh-CN/README.md`](developer/zh-CN/README.md): developer documentation index
- [`developer/zh-CN/ARCHITECTURE.md`](developer/zh-CN/ARCHITECTURE.md): modules and frozen boundaries
- [`developer/zh-CN/DEVELOPMENT.md`](developer/zh-CN/DEVELOPMENT.md): development and documentation workflow
- [`developer/zh-CN/DESIGN_RATIONALE.md`](developer/zh-CN/DESIGN_RATIONALE.md): architecture decisions and history
- [`developer/zh-CN/TESTING_AND_QUALIFICATION.md`](developer/zh-CN/TESTING_AND_QUALIFICATION.md): tests and real ADS qualification
- [`developer/zh-CN/RELEASE_PROCESS.md`](developer/zh-CN/RELEASE_PROCESS.md): source release process

Developer documents explain implementation decisions. They do not redefine
the public CLI or result contract; they link back to the English source of
truth to avoid translation drift.
