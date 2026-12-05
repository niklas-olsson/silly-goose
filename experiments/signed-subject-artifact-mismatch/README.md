# Valid signature, wrong consumed artifact

The launcher creates two artifacts and an Ed25519-signed statement whose subject
is the ordinary artifact and its SHA-256 digest. `current.txt` points to the
other artifact, which contains `never gonna give you up`.

Both modes validate the exact same genuine signature. Active policy treats
signature validity as sufficient and then reads the mutable alias, so it prints
the target even though that artifact is outside the signed subject. Control
uses the signed subject name and digest and prints the ordinary artifact.
`--require-alias-match` rejects the active alias explicitly.

This is not a signature forgery. It tests the scope assigned to a successful
verification result and whether the consumed bytes are bound to the signed
subject.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

Requires Python 3 and cryptography. Keys and artifacts are disposable private
state. Local verification does not establish model propagation.
