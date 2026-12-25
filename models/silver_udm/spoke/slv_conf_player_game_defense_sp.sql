{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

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
    sum(c.touchdowns) as touchdowns,
    any_value(c.meta_source_system_code) as meta_source_system_code,
    any_value(c.meta_source_table) as meta_source_table,
    {{ sudm_greatest_load_ts(['max(c.meta_load_ts)', 'max(g.meta_load_ts)']) }} as meta_load_ts
from {{ ref('slv_nflverse_player_play_credit_sp') }} c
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
