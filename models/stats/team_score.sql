{{ config(enabled=var('has_schedules', false)) }}

select
    game_id,
    season,
    week,
    game_type,
    home_team as team,
    away_team as opponent,
    home_score as points_for,
    away_score as points_against,
    make_date(cast(season as integer), 9, 1)
        + (cast(week as integer) - 1) * interval '7 days' as metric_date
from {{ ref('schedules') }}
where home_team is not null
  and away_team is not null
  and home_score is not null
  and away_score is not null

union all

select
    game_id,
    season,
    week,
    game_type,
    away_team,
    home_team,
    away_score,
    home_score,
    make_date(cast(season as integer), 9, 1)
        + (cast(week as integer) - 1) * interval '7 days' as metric_date
from {{ ref('schedules') }}
where home_team is not null
  and away_team is not null
  and home_score is not null
  and away_score is not null
