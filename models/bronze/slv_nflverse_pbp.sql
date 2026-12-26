{{ config(enabled=var('has_pbp', false)) }}

select
    src.*,
    {{ sudm_source_meta('nfl', 'pbp') }}
from {{ source('nflverse', 'pbp') }} as src
