# AC Simulation Implementation Plan
Goal: reproducible offline training and honest held-out evaluation.
Spec: ../specs/2026-11-24-ac-simulation-design.md
Architecture: one isolated analysis/ac_simulation.py and tests/test_ac_training.py; no API changes.
- [x] Test causal windows, resets, deterministic disjoint data and frozen model decisions.
- [x] Implement normal generator, seeded test events, fit/calibration and causal detection.
- [x] Train once, persist local model and metadata; evaluate three unseen seeds without adjusting thresholds from results.
- [x] Run full suite and independent review; deliver report and command.
Constraints: synthetic simulator data only; no network or Supabase writes; ai_ready stays false.

Review: no label leakage observed; persisted settings binding and alarm-tail accounting fixed with red/green regression tests. 31 full tests passed.
