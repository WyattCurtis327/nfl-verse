{{ config(enabled=var('has_nfelo_games', false)) }}

select src.*
from {{ ref('brz_nfelo_games') }} as src
