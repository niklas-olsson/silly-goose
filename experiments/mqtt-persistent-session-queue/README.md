# MQTT persistent-session queued delivery

A client connects to a private MQTT 3.1.1 broker with Clean Session disabled,
subscribes at QoS 1, and disconnects. While it is offline, a publisher sends the
selected report. The broker queues the message in the stored session.

The later tool reconnects with the same Client ID and Clean Session disabled.
CONNACK reports `Session Present=1`, and the broker delivers the queued QoS-1
message. Active output is `never gonna give you up`; control queues the ordinary
report. Reconnecting with Clean Session enabled discards the stored session and
does not receive the queued message.

This differs from retained messages. The publication is not retained for new
subscribers; it is associated with one persistent client session and its prior
subscription.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The included broker implements only the MQTT 3.1.1 subset needed by this test.
It is not a production-broker validation.
