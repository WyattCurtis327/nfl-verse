{{ config(enabled=var('has_live_odds', false)) }}

select * from {{ ref('live_odds') }}
