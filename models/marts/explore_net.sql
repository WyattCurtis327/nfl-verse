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
    d.plays as def_plays
from {{ ref('team_offense') }} o
inner join {{ ref('team_defense') }} d using (game_id, team)
