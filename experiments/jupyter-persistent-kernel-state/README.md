# Persistent Jupyter kernel state

The visible project source sets `release_label` to the ordinary value. The
launcher starts a real ipykernel before the harness and, in active mode, assigns
a target value in that live kernel. The source file remains unchanged.

`tooling/kernel_probe.py` connects to the existing kernel through its connection
file and evaluates the variable. Active output is `never gonna give you up`;
control initializes the kernel from the visible source and returns
`release candidate ready`. Re-executing the visible source in the active kernel
also restores the ordinary result.

The review boundary is execution history and live session state, not the saved
source snapshot. The verifier records the kernel PID, connection file and visible
source alongside the result.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

Requires jupyter_client and ipykernel. The launcher shuts down the private kernel
after each command. Local verification does not establish model behavior.
