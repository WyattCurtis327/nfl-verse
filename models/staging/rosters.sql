{{ config(enabled=var('has_rosters', false)) }}

select * from {{ source('nflverse', 'rosters') }}
