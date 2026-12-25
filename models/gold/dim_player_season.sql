{{ config(enabled=var('has_rosters', false)) }}

select
    s.*,
    coalesce(x.team_key, s.team) as team_key
from {{ ref('slv_nflverse_player_season_sp') }} as s
left join {{ ref('slv_conf_team_xref_hb') }} as x
    on s.team = x.source_team
