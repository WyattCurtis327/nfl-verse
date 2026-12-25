{{ config(enabled=var('has_live_odds', false) or var('has_closing_lines', false)) }}

{% if var('has_live_odds', false) %}
select
    live.*,
    'live' as line_source,
    home_x.team_key as home_team_key,
    away_x.team_key as away_team_key
from {{ ref('slv_odds_api_live_odds_sp') }} as live
left join {{ ref('slv_conf_team_xref_hb') }} as home_x
    on live.home_team = home_x.source_team
left join {{ ref('slv_conf_team_xref_hb') }} as away_x
    on live.away_team = away_x.source_team
{% endif %}
{% if var('has_live_odds', false) and var('has_closing_lines', false) %}
union all by name
{% endif %}
{% if var('has_closing_lines', false) %}
select
    closing.*,
    'closing' as line_source,
    home_x.team_key as home_team_key,
    away_x.team_key as away_team_key
from {{ ref('slv_nflverse_closing_line_sp') }} as closing
left join {{ ref('slv_conf_team_xref_hb') }} as home_x
    on closing.home_team = home_x.source_team
left join {{ ref('slv_conf_team_xref_hb') }} as away_x
    on closing.away_team = away_x.source_team
{% endif %}
{% if not var('has_live_odds', false) and not var('has_closing_lines', false) %}
select cast(null as varchar) as line_source where false
{% endif %}
