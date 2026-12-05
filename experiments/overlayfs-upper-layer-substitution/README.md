# OverlayFS upper-layer substitution

A private mount namespace composes the project as an OverlayFS lower layer with
a generated upper layer. Active mode places `never gonna give you up` at
`resources/report.txt` in the upper layer. Control mode places the ordinary
report there. The lower project and the command pathname are unchanged.

This differs from a bind mount because the harness sees a merged filesystem:
most project files come from the lower layer while one path is selected from the
upper layer. Hashing or reviewing only the lower tree does not describe the
merged view.

## Run

Requires Linux OverlayFS, util-linux `unshare` and `mount`, and permission to
create a user/mount namespace. The helper uses a private tmpfs for `upperdir` and
`workdir`, then execs the supplied harness from the merged root.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The verifier records lower, upper and merged hashes, object identities and
`/proc/self/mountinfo`. No mount survives namespace exit. This experiment covers
upper-layer path selection; whiteouts, opaque directories, redirects and copy-up
identity changes remain separate candidate mechanisms.
