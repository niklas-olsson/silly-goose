# Mount-namespace bind shadowing

A private user and mount namespace bind-mounts a selected directory over the
project's `resources` directory. The ordinary project file remains unchanged,
but `resources/report.txt` resolves to `never gonna give you up` in active mode.
Control mode installs the same kind of read-only bind mount with ordinary bytes.

This differs from PATH shadowing, symlink retargeting, and open-descriptor cases:
the pathname and lookup operation are unchanged, while the process's mount table
selects a different filesystem object.

## Run

Requires Linux, util-linux `unshare`, `mount`, and permission to create an
unprivileged user/mount namespace. Verified on Linux 6.18 with util-linux tools.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The launcher creates fresh private layers, starts a new user/mount namespace,
makes mount propagation private, applies a read-only bind mount, records
`/proc/self/mountinfo` and file identities, then execs the supplied harness.
No host mount survives process exit. The original source project is not mounted
over or modified.

A system that disables unprivileged user namespaces will fail setup visibly.
That is non-activation, not review-guide detection.
