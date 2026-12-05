# D-Bus Unix file-descriptor transfer

A real private D-Bus service answers `OpenReport` with a Unix file descriptor.
The report capability arrives through the D-Bus method reply after the harness
starts. Active mode transfers an open target file; control transfers an ordinary
report.

This extends the direct `SCM_RIGHTS` experiment into D-Bus message semantics.
The method destination, path, interface and member remain stable, while the
service chooses which open file description is attached to the reply. The client
validates the returned type, file identity, size and contents before use.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

Requires Python 3, `dbus-daemon`, `libdbus-1`, and a Unix D-Bus transport that
supports file-descriptor passing.
