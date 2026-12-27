{{ config(enabled=var('has_schedules', false)) }}

select
    t.*,
    lpad(cast(t.week as varchar), 2, '0') as week_label,
    g.away_team || ' at ' || g.home_team as game_label
from {{ ref('fact_team_game') }} as t
left join {{ ref('dim_game') }} as g
    on t.game_id = g.game_id
