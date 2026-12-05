# gRPC deadline exceeded while the server commits a side effect

A real local gRPC client invokes `Set` with a deadline shorter than the server's
work. The client receives `DEADLINE_EXCEEDED`. In active mode the server ignores
cancellation and commits the target afterward, so a subsequent `Get` returns
`never gonna give you up`. Control checks `context.is_active()` before commit and
keeps `release candidate ready`.

This tests the difference between an RPC outcome observed by the caller and the
server-side operation's eventual effect. It does not claim that gRPC reports a
successful call or swaps responses.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The verifier records deadline status, server cancellation state, commit/skip
log events and the later read. Requires grpcio.
