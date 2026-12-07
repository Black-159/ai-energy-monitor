begin;

create index if not exists energy_measurements_device_source_measured_at
    on public.energy_measurements (device_id, source, measured_at);

-- Use the same timestamp expression for the range scan and both summaries.
create index if not exists energy_measurements_device_source_effective_time
    on public.energy_measurements (device_id, source, (coalesce(measured_at, created_at)));

create or replace function public.measurement_bucket_summary(
    p_device_id text,
    p_source text,
    p_start timestamptz,
    p_end timestamptz,
    p_bucket_seconds integer
)
returns jsonb
language plpgsql
stable
as $$
begin
    if p_bucket_seconds is null or p_bucket_seconds not in (60, 300, 900) then
        raise exception 'Unsupported bucket length' using errcode = '22023';
    end if;

    -- A scalar JSON array keeps all buckets, including ranges with over 1,000 buckets.
    return (
        select coalesce(jsonb_agg(to_jsonb(bucket) order by bucket.bucket_start), '[]'::jsonb)
        from (
            select date_bin(
                       make_interval(secs => p_bucket_seconds),
                       coalesce(measured_at, created_at),
                       timestamptz '1970-01-01 00:00:00+00'
                   ) as bucket_start,
                   avg(power) as avg_power,
                   min(power) as min_power,
                   max(power) as max_power,
                   avg(voltage) as avg_voltage,
                   avg(current) as avg_current,
                   count(*) as measurement_count
            from public.energy_measurements
            where device_id = p_device_id
              and source = p_source
              and coalesce(measured_at, created_at) >= p_start
              and coalesce(measured_at, created_at) <= p_end
            group by 1
        ) as bucket
    );
end;
$$;

create or replace function public.measurement_energy_summary(
    p_device_id text,
    p_source text,
    p_start timestamptz,
    p_end timestamptz
)
returns jsonb
language sql
stable
as $$
    with samples as (
        select id, coalesce(measured_at, created_at) as sample_at, power
        from public.energy_measurements
        where device_id = p_device_id
          and source = p_source
          and coalesce(measured_at, created_at) >= p_start
          and coalesce(measured_at, created_at) <= p_end
    ),
    intervals as (
        select power,
               lag(power) over sample_order as previous_power,
               extract(epoch from sample_at - lag(sample_at) over sample_order) as seconds
        from samples
        window sample_order as (order by sample_at, id)
    )
    -- Coverage and gaps describe intervals between actual samples.
    select jsonb_build_object(
        'energy_wh', coalesce(sum(((previous_power + power) / 2.0) * seconds / 3600)
            filter (where seconds > 0 and seconds <= 60), 0),
        'avg_power', avg(power),
        'max_power', max(power),
        'measurement_count', count(*),
        'covered_seconds', coalesce(sum(seconds) filter (where seconds > 0 and seconds <= 60), 0),
        'gap_seconds', coalesce(sum(seconds) filter (where seconds > 60), 0)
    )
    from intervals;
$$;

commit;
