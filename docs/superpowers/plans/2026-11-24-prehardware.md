# Pre-hardware Implementation Plan
Goal: finish local pre-hardware reliability and experimental simulation analysis.
Spec: ../specs/2026-11-24-prehardware.md
- [x] Durable queue + HTTP retry/duplicate handling + regression tests.
- [x] Simulation AC API/table/live detector/checkpoints + causal/restart tests.
- [x] Health snapshots and panel, replay, setup docs and verification.
- [x] Independent final review and full test suite.
No shared branch push without existing authorization; no real-source model enable.

Verification: 47 Python tests plus Node dashboard execution checks passed. Independent review found no remaining P1. SQL002 execution and real local demo are pending user setup; AC_SIMULATION_AI remains false until then. No real-device model or production security claim.
