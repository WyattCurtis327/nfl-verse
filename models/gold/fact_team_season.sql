{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

with off as (
    select
        season,
        team,
        sum(epa) / nullif(sum(epa_plays), 0) as off_epa_per_play,
        sum(pass_epa) / nullif(sum(pass_epa_plays), 0) as pass_epa_per_play,
        sum(rush_epa) / nullif(sum(rush_epa_plays), 0) as rush_epa_per_play,
        sum(successes) / nullif(sum(success_plays), 0) as success_rate,
        sum(yards) / nullif(sum(plays), 0) as yards_per_play,
        sum(interceptions) as interceptions,
        sum(sacks_taken) as sacks_taken,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_conf_team_game_offense_sp') }}
    where game_type = 'REG'
    group by season, team
),

def as (
    select
        season,
        team,
        sum(epa_allowed) / nullif(sum(epa_plays), 0) as def_epa_per_play,
        sum(successes_allowed) / nullif(sum(success_plays), 0) as success_rate_allowed,
        sum(sacks) as sacks,
        sum(interceptions) as interceptions_forced,
        sum(fumbles_recovered) as fumbles_recovered,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_conf_team_game_defense_sp') }}
    where game_type = 'REG'
    group by season, team
),

pts as (
    select
        season,
        team,
        count(*) as games,
        sum(case when points_for > points_against then 1 else 0 end) as wins,
        sum(case when points_for < points_against then 1 else 0 end) as losses,
        sum(case when points_for = points_against then 1 else 0 end) as ties,
        sum(points_for) as points_for,
        sum(points_against) as points_against,
        sum(points_for) - sum(points_against) as point_diff,
        avg(points_for) as ppg,
        avg(points_against) as papg,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_conf_team_game_score_sp') }}
    where game_type = 'REG'
    group by season, team
)

select
    p.season,
    p.team,
    p.games,
    p.wins,
    p.losses,
    p.ties,
    p.points_for,
    p.points_against,
    p.point_diff,
    p.ppg,
    p.papg,
    o.off_epa_per_play,
    d.def_epa_per_play,
    o.off_epa_per_play - d.def_epa_per_play as net_epa,
    o.pass_epa_per_play,
    o.rush_epa_per_play,
    o.success_rate,
    d.success_rate_allowed,
    o.yards_per_play,
    o.interceptions,
    o.sacks_taken,
    d.sacks,
    d.interceptions_forced,
    d.fumbles_recovered,
    d.interceptions_forced + d.fumbles_recovered as takeaways,
    p.meta_source_system_code,
    p.meta_source_table,
    {{ sudm_greatest_load_ts(['p.meta_load_ts', 'o.meta_load_ts', 'd.meta_load_ts']) }} as meta_load_ts
from pts p
inner join off o using (season, team)
inner join def d using (season, team)
