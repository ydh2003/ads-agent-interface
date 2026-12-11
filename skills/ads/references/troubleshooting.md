# Troubleshoot ADS Bridge Lite

Check the ADS process and local result before retrying an interrupted job.
Record the bridge version, ADS build, transport, exact failure and whether
the job produced a current result.

```bash
python3 -m ads_bridge_lite --version
python3 -m ads_bridge_lite check-update --json
```

The check compares the local version with public version tags. Review the
linked release notes or the tagged source and commit history for the failing
operation. For a matching fix, use a separate checkout of the newer tag to
reproduce the problem when testing that version is in scope. Keep the site's
selected installation and workspace untouched. An unreachable check still
leaves local diagnosis available.

If the problem remains, search [open and closed issues](https://github.com/ydh2003/ads-agent-interface/issues?q=is%3Aissue)
for the error and ADS build. Reuse a matching issue. For a new report, fill in
the bridge version or commit, ADS build and OS, transport, expected and actual
results, a minimal reproduction, and which published version or fix was
checked. Use a fixture or a reduced example and public-safe error excerpts.
Review the report for credentials, host details, license data, paths, and
project contents before sharing it. [Bug report form](https://github.com/ydh2003/ads-agent-interface/issues/new?template=bug_report.yml)

When filing is authorized, create the issue with the connected GitHub tool
or the authenticated GitHub CLI and return its link. For `gh`, use
`gh issue create --repo ydh2003/ads-agent-interface --title "$title" --body-file "$body_file"`
with the prepared Markdown body. If filing is unavailable, hand off the
completed report together with the form link.
