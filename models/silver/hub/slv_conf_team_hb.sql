with seeded as (
    select
        team_key,
        any_value(team_name) as team_name,
        any_value(conference) as conference,
        any_value(division) as division
    from {{ ref('slv_seed_ref_team_map') }}
    group by team_key
),

observed as (
    select source_team
    from {{ ref('slv_conf_team_xref_hb') }}
    where nullif(trim(source_team), '') is not null
),

mapped as (
    select distinct
        coalesce(m.team_key, o.source_team) as team_key
    from observed o
    left join {{ ref('slv_seed_ref_team_map') }} m
        on m.source_team = o.source_team
    where nullif(trim(coalesce(m.team_key, o.source_team)), '') is not null
),

xref_meta as (
    select
        team_key,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_conf_team_xref_hb') }}
    group by team_key
)

select
    coalesce(s.team_key, u.team_key) as team_key,
    s.team_name,
    s.conference,
    s.division,
    coalesce(x.meta_source_system_code, 'seed') as meta_source_system_code,
    coalesce(x.meta_source_table, 'slv_seed_ref_team_map') as meta_source_table,
    coalesce(x.meta_load_ts, current_timestamp) as meta_load_ts
from seeded s
full outer join mapped u
    on s.team_key = u.team_key
left join xref_meta x
    on x.team_key = coalesce(s.team_key, u.team_key)
