{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

select
    g.*,
    coalesce(g.full_name, g.player_name) as player,
    g.team as game_team,
    g.team_key as game_team_key,
    {% if var('has_rosters', false) %}
    p.current_team,
    p.current_team_key
    {% else %}
    cast(null as varchar) as current_team,
    cast(null as varchar) as current_team_key
    {% endif %}
from {{ ref('fact_player_game') }} as g
{% if var('has_rosters', false) %}
left join {{ ref('dim_player') }} as p
    on g.player_id = p.player_id
{% endif %}
