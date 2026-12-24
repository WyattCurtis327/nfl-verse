{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

with game_types as (
    select game_id, any_value(game_type) as game_type
    from {{ ref('schedules') }}
    group by game_id
),

plays as (
    select
        p.season,
        p.week,
        p.game_id,
        s.game_type,
        p.posteam as team,
        p.defteam as opponent,
        p.play_type,
        p.epa,
        cast(p.success as double) as success,
        p.yards_gained,
        p.passing_yards,
        p.rushing_yards,
        cast(p.touchdown as double) as touchdown,
        cast(p.interception as double) as interception,
        cast(p.sack as double) as sack
    from {{ ref('pbp') }} p
    inner join game_types s using (game_id)
    where p.posteam is not null
      and p.defteam is not null
      and p.play_type in ('pass', 'run')
)

select
    season,
    week,
    game_id,
    game_type,
    team,
    opponent,
    make_date(cast(season as integer), 9, 1)
        + (cast(week as integer) - 1) * interval '7 days' as metric_date,
    count(*) as plays,
    count(*) filter (where play_type = 'pass') as pass_plays,
    count(*) filter (where play_type = 'run') as rush_plays,
    count(epa) as epa_plays,
    sum(epa) as epa,
    sum(epa) / nullif(count(epa), 0) as off_epa_per_play,
    count(epa) filter (where play_type = 'pass') as pass_epa_plays,
    sum(epa) filter (where play_type = 'pass') as pass_epa,
    sum(epa) filter (where play_type = 'pass')
        / nullif(count(epa) filter (where play_type = 'pass'), 0) as pass_epa_per_play,
    count(epa) filter (where play_type = 'run') as rush_epa_plays,
    sum(epa) filter (where play_type = 'run') as rush_epa,
    sum(epa) filter (where play_type = 'run')
        / nullif(count(epa) filter (where play_type = 'run'), 0) as rush_epa_per_play,
    count(success) as success_plays,
    sum(success) as successes,
    sum(success) / nullif(count(success), 0) as success_rate,
    sum(coalesce(yards_gained, 0)) as yards,
    sum(coalesce(yards_gained, 0)) / nullif(count(*), 0) as yards_per_play,
    sum(coalesce(passing_yards, 0)) as passing_yards,
    sum(coalesce(rushing_yards, 0)) as rushing_yards,
    sum(coalesce(touchdown, 0)) as touchdowns,
    sum(coalesce(interception, 0)) as interceptions,
    sum(coalesce(sack, 0)) as sacks_taken
from plays
group by season, week, game_id, game_type, team, opponent
