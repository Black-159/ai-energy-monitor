begin;
-- Existing energy_measurements table: additive migration; run in Supabase SQL Editor.
alter table public.energy_measurements add column if not exists power_factor double precision;
alter table public.energy_measurements add column if not exists energy_wh double precision;
alter table public.energy_measurements add column if not exists frequency_hz double precision;
-- No old rows are reclassified as AC and no values are converted automatically.

commit;
