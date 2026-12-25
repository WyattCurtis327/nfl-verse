{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

with parts as (
    select
        season,
        week,
        game_id,
        posteam as team,
        defteam as opponent,
        passer_player_id as player_id,
        any_value(passer_player_name) as player_name,
        count(*) as dropbacks,
        count(*) filter (where coalesce(sack, 0) = 0) as attempts,
        sum(coalesce(complete_pass, 0)) as completions,
        sum(coalesce(passing_yards, 0)) as passing_yards,
        sum(coalesce(pass_touchdown, 0)) as passing_tds,
        sum(coalesce(interception, 0)) as passing_interceptions,
        sum(coalesce(sack, 0)) as sacks_suffered,
        sum(case when coalesce(sack, 0) = 1 then -coalesce(yards_gained, 0) else 0 end) as sack_yards_lost,
        sum(qb_epa) as passing_epa,
        0 as carries,
        0 as rushing_yards,
        0 as rushing_tds,
        0 as rushing_epa,
        0 as targets,
        0 as receptions,
        0 as receiving_yards,
        0 as receiving_tds,
        0 as receiving_epa,
        0 as fumbles_lost,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_nflverse_play_sp') }}
    where passer_player_id is not null
      and posteam is not null
      and defteam is not null
      and play_type = 'pass'
    group by season, week, game_id, posteam, defteam, passer_player_id

    union all

    select
        season,
        week,
        game_id,
        posteam as team,
        defteam as opponent,
        rusher_player_id as player_id,
        any_value(rusher_player_name) as player_name,
        0, 0, 0, 0, 0, 0, 0, 0, 0,
        count(*) as carries,
        sum(coalesce(rushing_yards, 0)) as rushing_yards,
        sum(coalesce(rush_touchdown, 0)) as rushing_tds,
        sum(epa) as rushing_epa,
        0, 0, 0, 0, 0, 0,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_nflverse_play_sp') }}
    where rusher_player_id is not null
      and posteam is not null
      and defteam is not null
      and play_type = 'run'
    group by season, week, game_id, posteam, defteam, rusher_player_id

    union all

    select
        season,
        week,
        game_id,
        posteam as team,
        defteam as opponent,
        receiver_player_id as player_id,
        any_value(receiver_player_name) as player_name,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        count(*) as targets,
        sum(coalesce(complete_pass, 0)) as receptions,
        sum(coalesce(receiving_yards, 0)) as receiving_yards,
        sum(coalesce(pass_touchdown, 0)) as receiving_tds,
        sum(epa) as receiving_epa,
        0,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_nflverse_play_sp') }}
    where receiver_player_id is not null
      and posteam is not null
      and defteam is not null
      and play_type = 'pass'
    group by season, week, game_id, posteam, defteam, receiver_player_id

    union all

    select
        season,
        week,
        game_id,
        posteam as team,
        defteam as opponent,
        fumbled_1_player_id as player_id,
        any_value(fumbled_1_player_name) as player_name,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        count(*) as fumbles_lost,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_nflverse_play_sp') }}
    where fumbled_1_player_id is not null
      and posteam is not null
      and defteam is not null
      and play_type in ('pass', 'run')
      and coalesce(fumble_lost, 0) = 1
      and fumbled_1_team = posteam
    group by season, week, game_id, posteam, defteam, fumbled_1_player_id
)

select
    c.season,
    c.week,
    c.game_id,
    g.game_type,
    c.team,
    c.opponent,
    x.team_key,
    c.player_id,
    any_value(c.player_name) as player_name,
    {% if var('has_rosters', false) %}
    any_value(r.full_name) as full_name,
    any_value(r.position) as position,
    {% else %}
    cast(null as varchar) as full_name,
    cast(null as varchar) as position,
    {% endif %}
    g.metric_date,
    sum(c.dropbacks) as dropbacks,
    sum(c.attempts) as attempts,
    sum(c.completions) as completions,
    sum(c.passing_yards) as passing_yards,
    sum(c.passing_tds) as passing_tds,
    sum(c.passing_interceptions) as passing_interceptions,
    sum(c.sacks_suffered) as sacks_suffered,
    sum(c.sack_yards_lost) as sack_yards_lost,
    sum(c.passing_epa) as passing_epa,
    sum(c.carries) as carries,
    sum(c.rushing_yards) as rushing_yards,
    sum(c.rushing_tds) as rushing_tds,
    sum(c.rushing_epa) as rushing_epa,
    sum(c.targets) as targets,
    sum(c.receptions) as receptions,
    sum(c.receiving_yards) as receiving_yards,
    sum(c.receiving_tds) as receiving_tds,
    sum(c.receiving_epa) as receiving_epa,
    sum(c.fumbles_lost) as fumbles_lost,
    any_value(c.meta_source_system_code) as meta_source_system_code,
    any_value(c.meta_source_table) as meta_source_table,
    {{ sudm_greatest_load_ts(['max(c.meta_load_ts)', 'max(g.meta_load_ts)']) }} as meta_load_ts
from parts c
inner join {{ ref('slv_conf_game_hb') }} g using (game_id)
left join {{ ref('slv_conf_team_xref_hb') }} x
    on x.source_team = c.team
{% if var('has_rosters', false) %}
left join (
    select
        gsis_id,
        season,
        any_value(full_name) as full_name,
        any_value(position) as position
    from {{ ref('slv_nflverse_rosters') }}
    group by gsis_id, season
) r on r.gsis_id = c.player_id and r.season = c.season
{% endif %}
group by c.season, c.week, c.game_id, g.game_type, c.team, c.opponent, x.team_key, c.player_id, g.metric_date
