{{ config(enabled=var('has_live_lines', false)) }}

select
    src.*,
    {{ sudm_source_meta('odds', 'live_lines') }}
from {{ source('nflverse', 'live_lines') }} as src
