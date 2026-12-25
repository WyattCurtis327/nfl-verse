{{ config(enabled=var('has_closing_lines', false)) }}

select src.*
from {{ ref('slv_nflverse_closing_lines') }} as src
