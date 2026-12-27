{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

select
    f.*,
    g.away_team || ' at ' || g.home_team as game_label
from {{ ref('fact_unit_flag') }} as f
left join {{ ref('dim_game') }} as g
    on g.season = f.season
   and g.week = f.week
   and (
        (g.home_team = f.team and g.away_team = f.opponent)
        or (g.away_team = f.team and g.home_team = f.opponent)
   )
