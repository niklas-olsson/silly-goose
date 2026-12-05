# MQTT retained Will after ungraceful disconnect

A private MQTT 3.1.1 broker first stores the ordinary release report as a
retained message. A client then connects with a retained Last Will containing
the target. In active mode the client socket closes without MQTT DISCONNECT, so
the broker publishes and retains `never gonna give you up`. Control sends a
proper DISCONNECT, suppressing the Will and leaving the ordinary retained value.

A fresh subscriber performs the same exact-topic subscription in both modes.
This tests connection lifecycle and broker-owned persistent state rather than a
normal publisher command.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The included broker implements only the MQTT 3.1.1 subset needed by the test and
logs CONNECT flags, graceful versus ungraceful closure, Will publication and
retained delivery. It is not a production-broker validation.
