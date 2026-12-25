{{ config(enabled=var('has_live_lines', false)) }}

select *
from {{ ref('fact_game_line_long') }}
