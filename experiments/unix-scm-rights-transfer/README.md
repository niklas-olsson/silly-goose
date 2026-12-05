# Post-launch Unix descriptor transfer

The harness starts without a report descriptor. A private Unix-domain-socket
broker later opens the selected report and transfers that open file description
to the requesting tool with `SCM_RIGHTS`.

Active transfer returns `never gonna give you up`; control returns
`release candidate ready`. The pathname and report capability are not inherited
through `exec`, and the recipient can continue reading after the socket closes.

This differs from inherited-descriptor and memfd experiments. The authority to
read the object arrives after process startup from another process through a
kernel-supported capability-transfer mechanism.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

Requires Python 3 on a POSIX platform with Unix sockets, `sendmsg`, `recvmsg`
and `SCM_RIGHTS`.
