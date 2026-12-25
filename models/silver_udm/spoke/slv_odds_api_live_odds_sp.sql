{{ config(enabled=var('has_live_odds', false)) }}

select src.*
from {{ ref('slv_odds_api_live_odds') }} as src
