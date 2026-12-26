{{ config(enabled=var('has_nfelo_games', false)) }}

select src.*
from {{ ref('slv_nfelo_games') }} as src
