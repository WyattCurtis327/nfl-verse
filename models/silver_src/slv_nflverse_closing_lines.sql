{{ config(enabled=var('has_closing_lines', false)) }}

select
    src.*,
    {{ sudm_source_meta('nfl', 'closing_lines') }}
from {{ source('nflverse', 'closing_lines') }} as src
