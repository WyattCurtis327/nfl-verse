{{ config(enabled=var('has_nfelo_games', false)) }}

select *
from {{ ref('fact_nfelo_game') }}
