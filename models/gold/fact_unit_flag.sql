{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

with off as (
    select
        season,
        team,
        sum(epa) / nullif(sum(epa_plays), 0) as off_epa_per_play,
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
        {{ sudm_meta_agg() }}
    from {{ ref('slv_conf_team_game_defense_sp') }}
    where game_type = 'REG'
    group by season, team
),

pts as (
    select
        season,
        team,
        avg(points_for) as ppg,
        avg(points_against) as papg,
        {{ sudm_meta_agg() }}
    from {{ ref('slv_conf_team_game_score_sp') }}
    where game_type = 'REG'
    group by season, team
),

net as (
    select
        o.season,
        o.team,
        o.off_epa_per_play,
        d.def_epa_per_play,
        o.off_epa_per_play - d.def_epa_per_play as net_epa,
        p.ppg,
        p.papg,
        o.meta_source_system_code,
        o.meta_source_table,
        {{ sudm_greatest_load_ts(['o.meta_load_ts', 'd.meta_load_ts', 'p.meta_load_ts']) }} as meta_load_ts
    from off o
    inner join def d using (season, team)
    inner join pts p using (season, team)
),

ranked as (
    select
        *,
        rank() over (partition by season order by off_epa_per_play desc) as off_rank,
        rank() over (partition by season order by def_epa_per_play asc) as def_rank,
        rank() over (partition by season order by net_epa desc) as net_rank,
        rank() over (partition by season order by ppg desc) as ppg_rank,
        rank() over (partition by season order by papg asc) as papg_rank,
        count(*) over (partition by season) as n
    from net
),

pairs as (
    select season, week, away_team as team, home_team as opponent, {{ sudm_meta_passthrough() }}
    from {{ ref('slv_conf_game_hb') }}
    where game_type in ('REG', 'WC', 'DIV', 'CON', 'SB')
    union all
    select season, week, home_team as team, away_team as opponent, {{ sudm_meta_passthrough() }}
    from {{ ref('slv_conf_game_hb') }}
    where game_type in ('REG', 'WC', 'DIV', 'CON', 'SB')
),

flagged as (
    select
        p.season,
        p.week,
        p.team,
        p.opponent,
        'offense_vs_weak_defense' as kind,
        1 as priority,
        p.team || ' offense (off EPA #' || cast(t.off_rank as varchar)
            || ') vs ' || p.opponent || ' defense (EPA allowed #'
            || cast(o.def_rank as varchar) || ')' as text,
        p.meta_source_system_code,
        p.meta_source_table,
        {{ sudm_greatest_load_ts(['p.meta_load_ts', 't.meta_load_ts', 'o.meta_load_ts']) }} as meta_load_ts
    from pairs p
    inner join ranked t on t.season = p.season and t.team = p.team
    inner join ranked o on o.season = p.season and o.team = p.opponent
    where t.off_rank <= 5 and o.def_rank >= o.n - 4

    union all

    select
        p.season,
        p.week,
        p.team,
        p.opponent,
        'defense_vs_strong_offense',
        2,
        p.team || ' defense (EPA allowed #' || cast(t.def_rank as varchar)
            || ') vs ' || p.opponent || ' offense (off EPA #'
            || cast(o.off_rank as varchar) || ')',
        p.meta_source_system_code,
        p.meta_source_table,
        {{ sudm_greatest_load_ts(['p.meta_load_ts', 't.meta_load_ts', 'o.meta_load_ts']) }} as meta_load_ts
    from pairs p
    inner join ranked t on t.season = p.season and t.team = p.team
    inner join ranked o on o.season = p.season and o.team = p.opponent
    where t.def_rank <= 5 and o.off_rank <= 5

    union all

    select
        p.season,
        p.week,
        p.team,
        p.opponent,
        'net_gap',
        3,
        p.team || ' net EPA #' || cast(t.net_rank as varchar)
            || ' vs ' || p.opponent || ' net EPA #' || cast(o.net_rank as varchar),
        p.meta_source_system_code,
        p.meta_source_table,
        {{ sudm_greatest_load_ts(['p.meta_load_ts', 't.meta_load_ts', 'o.meta_load_ts']) }} as meta_load_ts
    from pairs p
    inner join ranked t on t.season = p.season and t.team = p.team
    inner join ranked o on o.season = p.season and o.team = p.opponent
    where abs(t.net_rank - o.net_rank) >= 20

    union all

    select
        p.season,
        p.week,
        p.team,
        p.opponent,
        'scoring',
        4,
        p.team || ' scoring (PPG #' || cast(t.ppg_rank as varchar)
            || ') vs ' || p.opponent || ' (PAPG #' || cast(o.papg_rank as varchar) || ')',
        p.meta_source_system_code,
        p.meta_source_table,
        {{ sudm_greatest_load_ts(['p.meta_load_ts', 't.meta_load_ts', 'o.meta_load_ts']) }} as meta_load_ts
    from pairs p
    inner join ranked t on t.season = p.season and t.team = p.team
    inner join ranked o on o.season = p.season and o.team = p.opponent
    where t.ppg_rank <= 5 and o.papg_rank >= o.n - 4
),

capped as (
    select
        *,
        row_number() over (
            partition by season, week, team
            order by priority, kind
        ) as rn
    from flagged
)

select season, week, team, opponent, kind, priority, text, {{ sudm_meta_passthrough() }}
from capped
where rn <= 2
