{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

with game_types as (
    select game_id, any_value(game_type) as game_type
    from {{ ref('schedules') }}
    group by game_id
),

credits as (
    select season, week, game_id, defteam as team, posteam as opponent,
           solo_tackle_1_player_id as player_id, solo_tackle_1_player_name as player_name,
           1 as solo_tackles, 0 as tackles_with_assist, 0 as assisted_tackles,
           0 as tackles_for_loss, 0 as tfl_yards, 0 as sacks, 0 as sack_yards,
           0 as qb_hits, 0 as interceptions, 0 as passes_defended,
           0 as fumbles_forced, 0 as fumbles_recovered, 0 as safeties, 0 as touchdowns
    from {{ ref('pbp') }}
    where solo_tackle_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           solo_tackle_2_player_id, solo_tackle_2_player_name,
           1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where solo_tackle_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           tackle_with_assist_1_player_id, tackle_with_assist_1_player_name,
           0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where tackle_with_assist_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           tackle_with_assist_2_player_id, tackle_with_assist_2_player_name,
           0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where tackle_with_assist_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           assist_tackle_1_player_id, assist_tackle_1_player_name,
           0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where assist_tackle_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           assist_tackle_2_player_id, assist_tackle_2_player_name,
           0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where assist_tackle_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           assist_tackle_3_player_id, assist_tackle_3_player_name,
           0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where assist_tackle_3_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           assist_tackle_4_player_id, assist_tackle_4_player_name,
           0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where assist_tackle_4_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           tackle_for_loss_1_player_id, tackle_for_loss_1_player_name,
           0, 0, 0, 1, -coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where tackle_for_loss_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           tackle_for_loss_2_player_id, tackle_for_loss_2_player_name,
           0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where tackle_for_loss_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           sack_player_id, sack_player_name,
           0, 0, 0, 0, 0, 1, -coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where sack_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           half_sack_1_player_id, half_sack_1_player_name,
           0, 0, 0, 0, 0, 0.5, -0.5 * coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where half_sack_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           half_sack_2_player_id, half_sack_2_player_name,
           0, 0, 0, 0, 0, 0.5, -0.5 * coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where half_sack_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           qb_hit_1_player_id, qb_hit_1_player_name,
           0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where qb_hit_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           qb_hit_2_player_id, qb_hit_2_player_name,
           0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where qb_hit_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           interception_player_id, interception_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
           case when coalesce(touchdown, 0) = 1 and td_player_id = interception_player_id then 1 else 0 end
    from {{ ref('pbp') }}
    where interception_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           pass_defense_1_player_id, pass_defense_1_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where pass_defense_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           pass_defense_2_player_id, pass_defense_2_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0
    from {{ ref('pbp') }}
    where pass_defense_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           forced_fumble_player_1_player_id, forced_fumble_player_1_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0
    from {{ ref('pbp') }}
    where forced_fumble_player_1_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           forced_fumble_player_2_player_id, forced_fumble_player_2_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0
    from {{ ref('pbp') }}
    where forced_fumble_player_2_player_id is not null and defteam is not null

    union all
    select season, week, game_id, defteam, posteam,
           fumble_recovery_1_player_id, fumble_recovery_1_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0,
           case when coalesce(touchdown, 0) = 1 and td_player_id = fumble_recovery_1_player_id then 1 else 0 end
    from {{ ref('pbp') }}
    where fumble_recovery_1_player_id is not null
      and defteam is not null
      and fumble_recovery_1_team = defteam

    union all
    select season, week, game_id, defteam, posteam,
           fumble_recovery_2_player_id, fumble_recovery_2_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0,
           case when coalesce(touchdown, 0) = 1 and td_player_id = fumble_recovery_2_player_id then 1 else 0 end
    from {{ ref('pbp') }}
    where fumble_recovery_2_player_id is not null
      and defteam is not null
      and fumble_recovery_2_team = defteam

    union all
    select season, week, game_id, defteam, posteam,
           safety_player_id, safety_player_name,
           0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0
    from {{ ref('pbp') }}
    where safety_player_id is not null and defteam is not null
)

select
    c.season,
    c.week,
    c.game_id,
    s.game_type,
    c.team,
    c.opponent,
    c.player_id,
    any_value(c.player_name) as player_name,
    {% if var('has_rosters', false) %}
    any_value(r.full_name) as full_name,
    any_value(r.position) as position,
    {% else %}
    cast(null as varchar) as full_name,
    cast(null as varchar) as position,
    {% endif %}
    make_date(cast(c.season as integer), 9, 1)
        + (cast(c.week as integer) - 1) * interval '7 days' as metric_date,
    sum(c.solo_tackles) as solo_tackles,
    sum(c.tackles_with_assist) as tackles_with_assist,
    sum(c.solo_tackles) + sum(c.tackles_with_assist) as tackles,
    sum(c.assisted_tackles) as assisted_tackles,
    sum(c.tackles_for_loss) as tackles_for_loss,
    sum(c.tfl_yards) as tfl_yards,
    sum(c.sacks) as sacks,
    sum(c.sack_yards) as sack_yards,
    sum(c.qb_hits) as qb_hits,
    sum(c.interceptions) as interceptions,
    sum(c.passes_defended) as passes_defended,
    sum(c.fumbles_forced) as fumbles_forced,
    sum(c.fumbles_recovered) as fumbles_recovered,
    sum(c.safeties) as safeties,
    sum(c.touchdowns) as touchdowns
from credits c
inner join game_types s using (game_id)
{% if var('has_rosters', false) %}
left join (
    select
        gsis_id,
        season,
        any_value(full_name) as full_name,
        any_value(position) as position
    from {{ ref('rosters') }}
    group by gsis_id, season
) r on r.gsis_id = c.player_id and r.season = c.season
{% endif %}
group by c.season, c.week, c.game_id, s.game_type, c.team, c.opponent, c.player_id
