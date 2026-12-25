{{ config(enabled=var('has_rosters', false)) }}

select *
from {{ ref('dim_player_season') }}
