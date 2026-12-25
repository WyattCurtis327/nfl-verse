{{ config(enabled=var('has_game_predictions', false)) }}

select *
from {{ ref('fact_game_prediction') }}
