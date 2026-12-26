{{ config(enabled=var('has_live_lines', false)) }}

select src.*
from {{ ref('slv_odds_api_live_lines') }} as src
