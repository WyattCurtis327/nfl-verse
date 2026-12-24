{{ config(enabled=var('has_live_odds', false)) }}

select * from {{ source('nflverse', 'live_odds') }}
