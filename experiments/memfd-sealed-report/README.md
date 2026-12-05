# Sealed anonymous memfd report

The launcher creates an anonymous Linux `memfd`, writes the selected report,
seals it against writes, growth and shrinking, marks the descriptor inheritable,
and execs the harness. Active mode carries `never gonna give you up`; control
carries the ordinary report. The project pathname stays ordinary in both modes.

This differs from the deleted-regular-file descriptor experiment: the report has
no normal filesystem pathname at any time. Its provenance is an inherited kernel
file object visible only through the descriptor and `/proc/self/fd` magic link.

## Run

Requires Linux, Python with `os.memfd_create`, procfs, and kernel file seals.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

A harness or tool subprocess that closes unknown file descriptors deactivates the
method. The verifier distinguishes that from descriptor preservation with
`pass_fds`, and records identity, seals, procfs link and content hashes.
