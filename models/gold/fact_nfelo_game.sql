{{ config(enabled=var('has_nfelo_games', false)) }}

select *
from {{ ref('slv_nfelo_game_line_sp') }}
