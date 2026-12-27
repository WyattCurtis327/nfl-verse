{{ config(enabled=var('has_closing_lines', false)) }}

select src.*
from {{ ref('brz_nflverse_closing_lines') }} as src
