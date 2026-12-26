{{ config(
    enabled=var('has_pbp', false) and var('has_schedules', false) and var('has_rosters', false),
    materialized='table'
) }}

with games as (
    select
        game_id,
        season,
        week,
        game_type,
        metric_date,
        home_team_key as home_team,
        away_team_key as away_team,
        home_team_key,
        away_team_key,
        {{ sudm_meta_passthrough() }}
    from {{ ref('slv_conf_game_hb') }}
),
rosters as (
    select
        s.season,
        s.gsis_id as player_id,
        s.full_name as player,
        s.position,
        s.team as roster_team,
        coalesce(x.team_key, s.team) as roster_team_key,
        s.status as roster_status,
        s.status = 'INA' as is_inactive,
        s.meta_source_system_code,
        s.meta_source_table,
        s.meta_load_ts
    from {{ ref('slv_nflverse_player_season_sp') }} as s
    left join {{ ref('slv_conf_team_xref_hb') }} as x
        on s.team = x.source_team
    where s.gsis_id is not null
    qualify row_number() over (
        partition by s.season, coalesce(x.team_key, s.team), s.gsis_id
        order by s.meta_load_ts desc
    ) = 1
),
appearances as (
    select
        coalesce(o.game_id, d.game_id) as game_id,
        coalesce(o.player_id, d.player_id) as player_id,
        coalesce(o.metric_date, d.metric_date) as metric_date,
        o.dropbacks,
        o.attempts,
        o.completions,
        o.passing_yards,
        o.passing_tds,
        o.passing_interceptions,
        o.sacks_suffered,
        o.passing_epa,
        o.carries,
        o.rushing_yards,
        o.rushing_tds,
        o.rushing_epa,
        o.targets,
        o.receptions,
        o.receiving_yards,
        o.receiving_tds,
        o.receiving_epa,
        o.fumbles_lost,
        d.tackles,
        d.assisted_tackles,
        d.tackles_for_loss,
        d.sacks as player_sacks,
        d.qb_hits,
        d.interceptions as player_interceptions,
        d.passes_defended,
        d.fumbles_forced,
        d.fumbles_recovered as player_fumbles_recovered,
        {{ sudm_greatest_load_ts(['o.meta_load_ts', 'd.meta_load_ts']) }} as meta_load_ts
    from {{ ref('slv_conf_player_game_offense_sp') }} as o
    full outer join {{ ref('slv_conf_player_game_defense_sp') }} as d
        on o.game_id = d.game_id
       and o.team = d.team
       and o.player_id = d.player_id
),
roster_games as (
    select
        g.game_id,
        g.season,
        g.week,
        g.game_type,
        g.metric_date,
        g.home_team,
        g.away_team,
        r.player_id,
        r.player,
        r.position,
        r.roster_team,
        r.roster_team_key,
        r.roster_status,
        r.is_inactive,
        g.meta_source_system_code,
        g.meta_source_table,
        {{ sudm_greatest_load_ts(['g.meta_load_ts', 'r.meta_load_ts']) }} as meta_load_ts
    from games as g
    inner join rosters as r
        on r.season = g.season
       and r.roster_team_key in (g.home_team_key, g.away_team_key)
),
ranked as (
    select
        rg.game_id,
        rg.roster_team_key,
        rg.player_id,
        a.dropbacks,
        a.attempts,
        a.completions,
        a.passing_yards,
        a.passing_tds,
        a.passing_interceptions,
        a.sacks_suffered,
        a.passing_epa,
        a.carries,
        a.rushing_yards,
        a.rushing_tds,
        a.rushing_epa,
        a.targets,
        a.receptions,
        a.receiving_yards,
        a.receiving_tds,
        a.receiving_epa,
        a.fumbles_lost,
        a.tackles,
        a.assisted_tackles,
        a.tackles_for_loss,
        a.player_sacks,
        a.qb_hits,
        a.player_interceptions,
        a.passes_defended,
        a.fumbles_forced,
        a.player_fumbles_recovered,
        a.meta_load_ts,
        row_number() over (
            partition by rg.game_id, rg.roster_team_key, rg.player_id
            order by a.metric_date desc, a.game_id desc
        ) as appearance_rank
    from roster_games as rg
    inner join appearances as a
        on a.player_id = rg.player_id
       and a.metric_date < rg.metric_date
)
select
    rg.game_id,
    rg.season,
    rg.week,
    rg.game_type,
    rg.metric_date,
    rg.home_team,
    rg.away_team,
    rg.player_id,
    rg.player,
    rg.position,
    rg.roster_team,
    rg.roster_team_key,
    rg.roster_status,
    rg.is_inactive,
    count(r.player_id) as prior_games,
    sum(r.dropbacks) as dropbacks,
    sum(r.attempts) as attempts,
    sum(r.completions) as completions,
    sum(r.passing_yards) as passing_yards,
    sum(r.passing_tds) as passing_tds,
    sum(r.passing_interceptions) as passing_interceptions,
    sum(r.sacks_suffered) as sacks_suffered,
    sum(r.passing_epa) as passing_epa,
    sum(r.carries) as carries,
    sum(r.rushing_yards) as rushing_yards,
    sum(r.rushing_tds) as rushing_tds,
    sum(r.rushing_epa) as rushing_epa,
    sum(r.targets) as targets,
    sum(r.receptions) as receptions,
    sum(r.receiving_yards) as receiving_yards,
    sum(r.receiving_tds) as receiving_tds,
    sum(r.receiving_epa) as receiving_epa,
    sum(r.fumbles_lost) as fumbles_lost,
    sum(r.tackles) as tackles,
    sum(r.assisted_tackles) as assisted_tackles,
    sum(r.tackles_for_loss) as tackles_for_loss,
    sum(r.player_sacks) as player_sacks,
    sum(r.qb_hits) as qb_hits,
    sum(r.player_interceptions) as player_interceptions,
    sum(r.passes_defended) as passes_defended,
    sum(r.fumbles_forced) as fumbles_forced,
    sum(r.player_fumbles_recovered) as player_fumbles_recovered,
    rg.meta_source_system_code,
    'fact_game_roster_form' as meta_source_table,
    {{ sudm_greatest_load_ts(['rg.meta_load_ts', 'max(r.meta_load_ts)']) }} as meta_load_ts
from roster_games as rg
left join ranked as r
    on r.game_id = rg.game_id
   and r.roster_team_key = rg.roster_team_key
   and r.player_id = rg.player_id
   and r.appearance_rank <= 12
group by
    rg.game_id,
    rg.season,
    rg.week,
    rg.game_type,
    rg.metric_date,
    rg.home_team,
    rg.away_team,
    rg.player_id,
    rg.player,
    rg.position,
    rg.roster_team,
    rg.roster_team_key,
    rg.roster_status,
    rg.is_inactive,
    rg.meta_source_system_code,
    rg.meta_source_table,
    rg.meta_load_ts
