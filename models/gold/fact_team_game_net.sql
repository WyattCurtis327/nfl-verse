{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

select
    o.season,
    o.week,
    o.game_id,
    o.game_type,
    o.team,
    o.opponent,
    o.off_epa_per_play,
    d.def_epa_per_play,
    o.off_epa_per_play - d.def_epa_per_play as net_epa,
    o.plays as off_plays,
    d.plays as def_plays,
    o.meta_source_system_code,
    o.meta_source_table,
    {{ sudm_greatest_load_ts(['o.meta_load_ts', 'd.meta_load_ts']) }} as meta_load_ts
from {{ ref('slv_conf_team_game_offense_sp') }} o
inner join {{ ref('slv_conf_team_game_defense_sp') }} d using (game_id, team)
