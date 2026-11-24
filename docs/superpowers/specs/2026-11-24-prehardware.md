# Pre-hardware completion
Approved: durable MQTT-to-HTTP outbox, restart-safe retries and duplicate verification, connection status, simulation-only live AC model/alarm panel, setup docs/tests.
Do not claim plug-and-play without selected hardware. Real source=device AI stays disabled. No mains wiring or production deployment.
Implementation decisions: SQLite spool persists before QoS1 ACK; stable subscriber session; retry transient HTTP failures, quarantine permanent failures, compare stored measurement on UUID conflict. Explicit AC_SIMULATION_AI flag controls separate AC endpoints/table; DC routes untouched. Live detector uses model-bound settings and restart-safe SQLite checkpoint containing pending completed events. Health snapshots distinguish stale processes and DB errors.
Model remains experimental with known false alarms. Hardware adapter and private broker depend on device selection.
