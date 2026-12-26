{{ config(enabled=var('has_game_predictions', false)) }}

with latest as (
    select season, week, max(predicted_at) as predicted_at
    from {{ ref('slv_model_game_prediction_sp') }}
    group by season, week
)

select g.*
from {{ ref('slv_model_game_prediction_sp') }} g
inner join latest l
    on g.season = l.season
   and g.week = l.week
   and g.predicted_at = l.predicted_at
