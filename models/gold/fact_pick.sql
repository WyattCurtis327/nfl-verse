{{ config(enabled=var('has_game_predictions', false)) }}

with snap as (
    select * from {{ ref('slv_conf_game_prediction_snapshot_sp') }}
),

ens as (
    select * from snap where model_id = 'ensemble'
),

base as (
    select * from snap where model_id <> 'ensemble'
),

spread_plays as (
    select
        e.season,
        e.week,
        e.away_abbr || '@' || e.home_abbr as game,
        'spread' as market,
        e.spread_pick as pick,
        e.home_spread as line,
        e.spread_confidence as confidence,
        cast(count(*) filter (where b.spread_pick = e.spread_pick) as integer) as models_agree,
        cast(count(b.model_id) as integer) as n_base_models,
        any_value(e.meta_source_system_code) as meta_source_system_code,
        any_value(e.meta_source_table) as meta_source_table,
        max(e.meta_load_ts) as meta_load_ts
    from ens e
    left join base b
        on b.season = e.season
       and b.week = e.week
       and b.away_abbr = e.away_abbr
       and b.home_abbr = e.home_abbr
    where e.spread_confidence >= {{ var('pick_threshold') }}
    group by e.season, e.week, e.away_abbr, e.home_abbr,
             e.spread_pick, e.home_spread, e.spread_confidence
),

total_plays as (
    select
        e.season,
        e.week,
        e.away_abbr || '@' || e.home_abbr as game,
        'total' as market,
        e.total_pick as pick,
        e.total_line as line,
        e.total_confidence as confidence,
        cast(count(*) filter (where b.total_pick = e.total_pick) as integer) as models_agree,
        cast(count(b.model_id) as integer) as n_base_models,
        any_value(e.meta_source_system_code) as meta_source_system_code,
        any_value(e.meta_source_table) as meta_source_table,
        max(e.meta_load_ts) as meta_load_ts
    from ens e
    left join base b
        on b.season = e.season
       and b.week = e.week
       and b.away_abbr = e.away_abbr
       and b.home_abbr = e.home_abbr
    where e.total_confidence >= {{ var('pick_threshold') }}
    group by e.season, e.week, e.away_abbr, e.home_abbr,
             e.total_pick, e.total_line, e.total_confidence
)

select * from spread_plays
union all
select * from total_plays
