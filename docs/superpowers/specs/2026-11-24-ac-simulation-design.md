# AC simulation model
Approved scope: a separate offline model for the existing 45–55 W AC load simulation; not a real appliance model.
Approach: retain the DC research untouched. Train Isolation Forest on normal rolling features, calibrate only with a disjoint normal run, evaluate frozen decisions on independent seeded event scenarios.
Features: trailing 10-sample mean active power and mean power factor. Off periods and non-1-second gaps reset windows. Five consecutive suspicious samples form an AI alert; a 75 W rule is an explicitly synthetic baseline.
Do not enable API/live alarm routes or change ai_ready. Persist local model, lineage metadata, and evaluation report. Report per-event hits/delays and false alarm episodes; do not claim real-device accuracy.
Alternatives: reuse DC model rejected due to different load; wait for hardware reserved for real validation. User selected AC simulation first.
