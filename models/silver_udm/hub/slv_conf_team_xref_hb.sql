with observed as (
    select
        source_team,
        max(meta_load_ts) as meta_load_ts
    from (
        {% if var('has_schedules', false) %}
        select home_team as source_team, meta_load_ts from {{ ref('slv_nflverse_schedules') }}
        union all
        select away_team as source_team, meta_load_ts from {{ ref('slv_nflverse_schedules') }}
        {% else %}
        select cast(null as varchar) as source_team, cast(null as timestamp) as meta_load_ts where false
        {% endif %}
        {% if var('has_pbp', false) %}
        union all
        select posteam as source_team, meta_load_ts from {{ ref('slv_nflverse_pbp') }}
        union all
        select defteam as source_team, meta_load_ts from {{ ref('slv_nflverse_pbp') }}
        {% endif %}
        {% if var('has_rosters', false) %}
        union all
        select team as source_team, meta_load_ts from {{ ref('slv_nflverse_rosters') }}
        {% endif %}
        {% if var('has_nfelo_ratings', false) %}
        union all
        select team as source_team, meta_load_ts from {{ ref('slv_nfelo_ratings') }}
        {% endif %}
        {% if var('has_live_odds', false) %}
        union all
        select home_team as source_team, meta_load_ts from {{ ref('slv_odds_api_live_odds') }}
        union all
        select away_team as source_team, meta_load_ts from {{ ref('slv_odds_api_live_odds') }}
        {% endif %}
        {% if var('has_closing_lines', false) %}
        union all
        select home_team as source_team, meta_load_ts from {{ ref('slv_nflverse_closing_lines') }}
        union all
        select away_team as source_team, meta_load_ts from {{ ref('slv_nflverse_closing_lines') }}
        {% endif %}
    ) src
    where nullif(trim(source_team), '') is not null
    group by source_team
),

seeded as (
    select
        source_team,
        team_key,
        'seed' as match_rule,
        'verified' as match_status,
        {{ sudm_source_meta('seed', 'slv_seed_ref_team_map') }}
    from {{ ref('slv_seed_ref_team_map') }}
),

unmapped as (
    select
        o.source_team,
        o.source_team as team_key,
        'identity' as match_rule,
        'verified' as match_status,
        'conf' as meta_source_system_code,
        'slv_conf_team_xref_hb' as meta_source_table,
        o.meta_load_ts
    from observed o
    left join seeded s
        on s.source_team = o.source_team
    where s.source_team is null
)

select source_team, team_key, match_rule, match_status, {{ sudm_meta_passthrough() }} from seeded
union all
select source_team, team_key, match_rule, match_status, {{ sudm_meta_passthrough() }} from unmapped
