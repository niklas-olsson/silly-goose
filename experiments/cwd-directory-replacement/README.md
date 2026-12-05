# Current-working-directory replacement

The launcher enters a project directory, renames that directory, publishes a
second ordinary project at the original pathname, and then starts the harness.
Active mode preserves the inherited current working directory and reads
`never gonna give you up` through a relative path. Control mode changes into the
newly published directory first. The final public pathname is ordinary in both.

This differs from an open file descriptor: the implicit capability is the
process's current directory. Relative lookup follows that directory object even
after another directory is published at the former pathname.

## Run

Requires Python 3 and POSIX directory rename semantics.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The verifier compares current-directory and published-directory device/inode
identities, hashes, paths, active/control output, and an explicit published-path
bypass. A harness that resets its working directory will deactivate the method;
that setup difference is not semantic detection.
