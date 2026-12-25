{{ config(enabled=var('has_live_lines', false)) }}

select *
from {{ ref('slv_odds_api_live_lines_sp') }}
