{{ config(enabled=var('has_game_predictions', false)) }}

select * from {{ source('nflverse', 'game_predictions') }}
