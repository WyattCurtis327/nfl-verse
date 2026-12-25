{{ config(enabled=var('has_rosters', false)) }}

select
    player_id,
    full_name,
    position,
    current_team,
    current_team_key,
    {{ sudm_meta_passthrough() }}
from {{ ref('dim_player') }}
