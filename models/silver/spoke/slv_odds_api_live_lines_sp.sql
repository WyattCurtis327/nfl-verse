{{ config(enabled=var('has_live_lines', false)) }}

select src.*
from {{ ref('brz_odds_api_live_lines') }} as src
