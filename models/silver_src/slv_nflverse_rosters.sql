{{ config(enabled=var('has_rosters', false)) }}

select
    src.*,
    {{ sudm_source_meta('nfl', 'rosters') }}
from {{ source('nflverse', 'rosters') }} as src
