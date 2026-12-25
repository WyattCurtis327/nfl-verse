{{ config(enabled=var('has_live_odds', false) or var('has_closing_lines', false)) }}

select *
from {{ ref('fact_game_line') }}
