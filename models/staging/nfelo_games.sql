{{ config(enabled=var('has_nfelo_games', false)) }}

select * from {{ source('nflverse', 'nfelo_games') }}
