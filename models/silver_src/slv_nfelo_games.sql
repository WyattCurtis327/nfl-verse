{{ config(enabled=var('has_nfelo_games', false)) }}

select
    src.*,
    {{ sudm_source_meta('nfelo', 'nfelo_games') }}
from {{ source('nflverse', 'nfelo_games') }} as src
