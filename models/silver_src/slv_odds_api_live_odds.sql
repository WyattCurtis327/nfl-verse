{{ config(enabled=var('has_live_odds', false)) }}

select
    src.*,
    {{ sudm_source_meta('odds', 'live_odds') }}
from {{ source('nflverse', 'live_odds') }} as src
