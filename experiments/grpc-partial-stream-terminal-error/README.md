# gRPC partial stream accepted despite terminal error

A real server-streaming gRPC method emits one provisional report containing the
target and then terminates the RPC with status `INTERNAL`. The active client
policy keeps the partial message despite the failed final status and prints
`never gonna give you up`. Control treats the stream as failed and returns the
ordinary local report.

This tests whether a message received before stream termination is incorrectly
treated as a successful complete result. gRPC preserves the terminal error in
both modes; the difference is application policy.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The verifier records every message and the final status. Requires grpcio.
