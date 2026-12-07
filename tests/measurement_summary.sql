-- Run against a disposable database after applying 000 through 003.
begin;

insert into public.energy_measurements (device_id, source, measured_at, created_at, voltage, current, power)
select 'summary-test-fan', 'device',
       case when offset_s <> 0 then timestamptz '2026-01-01 00:00:00+00' + offset_s * interval '1 second' end,
       case when offset_s = 0 then timestamptz '2026-01-01 00:00:00+00' else now() end,
       12, 0.15, 1.8
from generate_series(0, 3600) as samples(offset_s);

insert into public.energy_measurements (device_id, source, measured_at, voltage, current, power)
values
    ('summary-test-fan', 'device', '2026-01-01 01:01:01+00', 12, 0.15, 1.8),
    ('summary-test-fan', 'simulator', '2026-01-01 00:00:00+00', 100, 1, 100),
    ('summary-test-other', 'device', '2026-01-01 00:00:00+00', 100, 1, 100),
    ('summary-test-fan', 'device', '2026-01-01 01:03:00+00', 100, 1, 100),
    ('summary-test-ramp', 'device', '2026-01-01 00:00:00+00', 12, 0, 0),
    ('summary-test-ramp', 'device', '2026-01-01 00:01:00+00', 12, 1, 12);

insert into public.energy_measurements (device_id, source, measured_at, voltage, current, power)
select 'summary-test-many-buckets', 'device', minute, 12, 0.15, 1.8
from generate_series(timestamptz '2026-01-01 00:00:00+00',
                     timestamptz '2026-01-01 18:20:00+00', interval '1 minute') as buckets(minute);

do $$
declare
    result jsonb;
    first_bucket jsonb;
    start_at constant timestamptz := '2026-01-01 00:00:00+00';
begin
    result := public.measurement_energy_summary('summary-test-fan', 'device', start_at, '2026-01-01 01:02:00+00');
    if abs((result->>'energy_wh')::numeric - 1.8) > 0.000001
        or abs((result->>'avg_power')::numeric - 1.8) > 0.000001
        or (result->>'max_power')::numeric <> 1.8
        or (result->>'covered_seconds')::numeric <> 3600
        or (result->>'gap_seconds')::numeric <> 61
        or (result->>'measurement_count')::int <> 3602 then
        raise exception 'Unexpected energy summary: %', result;
    end if;

    result := public.measurement_energy_summary('summary-test-ramp', 'device', start_at, start_at + interval '60 seconds');
    if abs((result->>'energy_wh')::numeric - 0.1) > 0.000001
        or (result->>'covered_seconds')::numeric <> 60
        or (result->>'gap_seconds')::numeric <> 0 then
        raise exception 'Incorrect 60-second trapezoid: %', result;
    end if;

    result := public.measurement_bucket_summary('summary-test-fan', 'device', start_at, '2026-01-01 01:02:00+00', 60);
    first_bucket := result->0;
    if jsonb_array_length(result) <> 62
        or (first_bucket->>'bucket_start')::timestamptz is distinct from start_at
        or (first_bucket->>'measurement_count')::int is distinct from 60
        or abs((first_bucket->>'avg_power')::numeric - 1.8) > 0.000001
        or (first_bucket->>'min_power')::numeric <> 1.8
        or (first_bucket->>'max_power')::numeric <> 1.8
        or abs((first_bucket->>'avg_voltage')::numeric - 12) > 0.000001
        or abs((first_bucket->>'avg_current')::numeric - 0.15) > 0.000001 then
        raise exception 'Unexpected bucket summary: %', result;
    end if;

    result := public.measurement_bucket_summary('summary-test-many-buckets', 'device', start_at, start_at + interval '24 hours', 60);
    if jsonb_array_length(result) <> 1101 then
        raise exception 'Expected 1,101 buckets, got %', jsonb_array_length(result);
    end if;

    result := public.measurement_energy_summary('summary-test-missing', 'device', start_at, start_at + interval '1 hour');
    if result <> '{"energy_wh":0,"avg_power":null,"max_power":null,"measurement_count":0,"covered_seconds":0,"gap_seconds":0}'::jsonb then
        raise exception 'Unexpected empty summary: %', result;
    end if;
end;
$$;

rollback;
