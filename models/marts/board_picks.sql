{{ config(enabled=var('has_game_predictions', false)) }}

with latest as (
    select season, week, max(predicted_at) as predicted_at
    from {{ ref('game_predictions') }}
    group by season, week
)

select g.*
from {{ ref('game_predictions') }} g
inner join latest l
    on g.season = l.season
   and g.week = l.week
   and g.predicted_at = l.predicted_at
