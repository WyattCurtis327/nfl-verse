{{ config(enabled=var('has_schedules', false)) }}

select
    s.*,
    home_x.team_key as home_team_key,
    away_x.team_key as away_team_key,
    coalesce(
        try_cast(s.gameday as date),
        make_date(cast(s.season as integer), 9, 1)
            + (cast(s.week as integer) - 1) * interval '7 days'
    ) as metric_date
from {{ ref('slv_nflverse_schedules') }} s
left join {{ ref('slv_conf_team_xref_hb') }} home_x
    on home_x.source_team = s.home_team
left join {{ ref('slv_conf_team_xref_hb') }} away_x
    on away_x.source_team = s.away_team
where s.game_id is not null
