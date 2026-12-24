{{ config(enabled=var('has_pbp', false)) }}

select * from {{ source('nflverse', 'pbp') }}
