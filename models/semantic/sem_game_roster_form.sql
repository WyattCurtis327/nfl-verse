{{ config(enabled=var('has_pbp', false) and var('has_schedules', false) and var('has_rosters', false)) }}

select
    *,
    away_team || ' at ' || home_team as game_label
from {{ ref('fact_game_roster_form') }}
