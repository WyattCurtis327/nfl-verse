{{ config(enabled=var('has_game_predictions', false)) }}

select src.*
from {{ ref('brz_model_game_predictions') }} as src
