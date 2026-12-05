# HTTP range resumption across representation versions

A private HTTP origin begins with representation v1, serves bytes 0–11, and
then switches to v2. Neither complete representation contains
`never gonna give you up`.

The active client resumes with `Range: bytes=12-` but no representation
validator. The origin therefore supplies bytes 12 onward from v2, and the client
appends them to the v1 prefix, producing the target. Control sends
`If-Range: "v1"`; because the current ETag is `"v2"`, the server ignores the
range and returns the complete current representation with status 200, which the
client uses as a replacement.

This tests whether an assembled artifact ever existed as one coherent source
version. The verifier records both status codes, ETags, Content-Range headers and
response bodies, and checks exact active/control output.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The fixture uses Python's HTTP client and server over loopback. It validates the
range/version interaction, not the behavior of every resumable downloader.
