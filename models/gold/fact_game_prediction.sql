{{ config(enabled=var('has_game_predictions', false)) }}

select *
from {{ ref('slv_conf_game_prediction_snapshot_sp') }}
