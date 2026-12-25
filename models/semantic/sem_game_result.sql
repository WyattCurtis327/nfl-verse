{{ config(enabled=var('has_schedules', false)) }}

select *
from {{ ref('fact_game_result') }}
