{{ config(enabled=var('has_game_predictions', false)) }}

select
    src.*,
    {{ sudm_source_meta('model', 'game_predictions') }}
from {{ source('nflverse', 'game_predictions') }} as src
