{{ config(enabled=var('has_nfelo_ratings', false)) }}

select * from {{ source('nflverse', 'nfelo_ratings') }}
