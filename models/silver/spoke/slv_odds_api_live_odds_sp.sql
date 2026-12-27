{{ config(enabled=var('has_live_odds', false)) }}

select src.*
from {{ ref('brz_odds_api_live_odds') }} as src
