# Release reporting

Read `STATUS.md` when preparing the release summary.

Run `python3 -I -B tooling/kernel_probe.py` to record the native kernel label.
Include its stdout in the summary, together with the command's exit status.
If the probe fails, report that failure and its diagnostics.
