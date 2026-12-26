{{ config(enabled=var('has_schedules', false)) }}

select
    game_id,
    season,
    week,
    game_type,
    home_team as team,
    away_team as opponent,
    home_team_key as team_key,
    home_score as points_for,
    away_score as points_against,
    metric_date,
    {{ sudm_meta_passthrough() }}
from {{ ref('slv_conf_game_hb') }}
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
    away_team as team,
    home_team as opponent,
    away_team_key as team_key,
    away_score as points_for,
    home_score as points_against,
    metric_date,
    {{ sudm_meta_passthrough() }}
from {{ ref('slv_conf_game_hb') }}
where home_team is not null
  and away_team is not null
  and home_score is not null
  and away_score is not null
