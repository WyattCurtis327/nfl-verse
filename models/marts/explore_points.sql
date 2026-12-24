{{ config(enabled=var('has_schedules', false)) }}

select
    season,
    week,
    game_type,
    team,
    opponent,
    points_for,
    points_against,
    points_for - points_against as point_diff
from (
    select
        season,
        week,
        game_type,
        home_team as team,
        away_team as opponent,
        home_score as points_for,
        away_score as points_against
    from {{ ref('schedules') }}
    where home_team is not null
      and away_team is not null
      and home_score is not null
      and away_score is not null
    union all
    select
        season,
        week,
        game_type,
        away_team as team,
        home_team as opponent,
        away_score as points_for,
        home_score as points_against
    from {{ ref('schedules') }}
    where home_team is not null
      and away_team is not null
      and home_score is not null
      and away_score is not null
)
