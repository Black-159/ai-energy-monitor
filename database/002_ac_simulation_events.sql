-- Simulation-only events; no changes to legacy DC alarm table.
begin;
create table if not exists public.ac_simulation_events (
 event_id uuid primary key,
 created_at timestamptz not null default now(),
 device_id text not null check (device_id='ac-demo-01'),
 source text not null check (source='simulator'),
 model_id text not null check (model_id ~ '^[0-9a-f]{64}$'),
 alarm_type text not null check (alarm_type in ('rule','ai')),
 start_measurement_id uuid not null references public.energy_measurements(measurement_id),
 started_at timestamptz not null,ended_at timestamptz not null,
 start_power double precision not null check (start_power>=0 and start_power<'Infinity'::double precision),
 check (ended_at>started_at)
);
alter table public.ac_simulation_events enable row level security;
create index if not exists ac_simulation_events_recent on public.ac_simulation_events(device_id,model_id,started_at desc);
commit;
