{{ config(enabled=var('has_nfelo_ratings', false)) }}

select
    src.*,
    {{ sudm_source_meta('nfelo', 'nfelo_ratings') }}
from {{ source('nflverse', 'nfelo_ratings') }} as src
