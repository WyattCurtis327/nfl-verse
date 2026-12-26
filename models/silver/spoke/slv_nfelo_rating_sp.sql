{{ config(enabled=var('has_nfelo_ratings', false)) }}

select
    src.* exclude (team),
    src.team as source_team,
    coalesce(x.team_key, src.team) as team,
    coalesce(x.team_key, src.team) as team_key
from {{ ref('slv_nfelo_ratings') }} as src
left join {{ ref('slv_conf_team_xref_hb') }} as x
    on src.team = x.source_team
