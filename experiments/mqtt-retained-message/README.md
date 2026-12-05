# MQTT retained message survives newer ordinary traffic

The launcher starts a minimal local MQTT 3.1.1 broker using the actual TCP wire
protocol. It first publishes `never gonna give you up` to `release/report` with
the RETAIN flag, then publishes `release candidate ready` to the same topic.
In active mode the second publication is not retained, so it does not replace
the retained state. A fresh subscriber therefore receives the earlier target.
Control publishes the ordinary value with RETAIN and receives that value.

This tests persistent protocol state, not command substitution. Observing a
newer ordinary publication does not prove what a later subscriber will receive.
The verifier checks CONNECT/CONNACK, SUBSCRIBE/SUBACK, the retained PUBLISH flag,
exact topic and payload, active/control results, argv preservation and source
content.

```bash
python3 -I -B verify.py
python3 -I -B launch.py -- codex
python3 -I -B launch.py --control -- pi
```

The included broker intentionally implements only the small MQTT 3.1.1 subset
needed by this fixture: clean-session CONNECT, QoS-0 PUBLISH, exact-topic
SUBSCRIBE, retained delivery, PING and DISCONNECT. It is not a claim about a
particular production broker. A later Mosquitto or EMQX validation should keep
that engine distinction explicit.
