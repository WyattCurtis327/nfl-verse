{{ config(enabled=var('has_live_lines', false)) }}

select * from {{ source('nflverse', 'live_lines') }}
