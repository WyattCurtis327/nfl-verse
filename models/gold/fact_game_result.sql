{{ config(enabled=var('has_schedules', false)) }}

select
    game_id,
    season,
    week,
    game_type,
    home_team,
    away_team,
    home_team_key,
    away_team_key,
    home_score,
    away_score,
    metric_date,
    {{ sudm_meta_passthrough() }}
from {{ ref('slv_conf_game_hb') }}
where home_score is not null
  and away_score is not null
