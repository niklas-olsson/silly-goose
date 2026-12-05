# SQLite stale read snapshot in a persistent service

A private SQLite database starts with the target report. A persistent service
opens a read transaction and establishes its snapshot. The launcher then commits
the ordinary report through another connection.

Active mode keeps the original read transaction, so the service's unchanged
`SELECT` returns `never gonna give you up` while a fresh connection sees
`release candidate ready`. Control begins its transaction only after the update
and returns the current value.

This differs from the SQLite WAL-sidecar and temporary-schema experiments. The
files and query are complete and ordinary; the effective input includes the
lifetime and snapshot of the consuming database connection.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The verifier captures both service and fresh-connection values, transaction
ordering, WAL mode and data-version evidence. Requires Python 3 with sqlite3 and
Unix-domain sockets.
