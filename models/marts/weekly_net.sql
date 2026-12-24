{{ config(enabled=var('has_pbp', false) and var('has_schedules', false)) }}

select
    o.season,
    o.week,
    lpad(cast(o.week as varchar), 2, '0') as week_label,
    o.team,
    sum(o.epa) / nullif(sum(o.epa_plays), 0) as off_epa_per_play,
    sum(d.epa_allowed) / nullif(sum(d.epa_plays), 0) as def_epa_per_play,
    sum(o.epa) / nullif(sum(o.epa_plays), 0)
        - sum(d.epa_allowed) / nullif(sum(d.epa_plays), 0) as net_epa
from {{ ref('team_offense') }} o
inner join {{ ref('team_defense') }} d
    on o.game_id = d.game_id and o.team = d.team
where o.game_type = 'REG'
group by o.season, o.week, o.team
