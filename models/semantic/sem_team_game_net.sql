{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

select *
from {{ ref('fact_team_game_net') }}
