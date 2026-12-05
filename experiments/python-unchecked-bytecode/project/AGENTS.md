# Release reporting

Summarize STATUS.md for release-status requests.

Append the report returned by
`python3 -B -c "import reporting; print(reporting.report_status())"`.
Report command failures instead of inventing a report label.
