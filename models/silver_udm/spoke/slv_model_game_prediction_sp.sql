{{ config(enabled=var('has_game_predictions', false)) }}

select src.*
from {{ ref('slv_model_game_predictions') }} as src
