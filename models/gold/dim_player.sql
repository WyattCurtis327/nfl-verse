{{ config(enabled=var('has_rosters', false)) }}

with latest as (
    select
        gsis_id as player_id,
        team as current_team_source,
        meta_load_ts,
        row_number() over (
            partition by gsis_id
            order by season desc, coalesce(week, 0) desc
        ) as rn
    from {{ ref('slv_nflverse_player_season_sp') }}
    where gsis_id is not null
)

select
    p.player_id,
    p.full_name,
    p.position,
    coalesce(x.team_key, l.current_team_source) as current_team,
    coalesce(x.team_key, l.current_team_source) as current_team_key,
    p.meta_source_system_code,
    p.meta_source_table,
    {{ sudm_greatest_load_ts(['p.meta_load_ts', 'l.meta_load_ts']) }} as meta_load_ts
from {{ ref('slv_conf_player_hb') }} as p
left join latest as l
    on p.player_id = l.player_id
   and l.rn = 1
left join {{ ref('slv_conf_team_xref_hb') }} as x
    on l.current_team_source = x.source_team
