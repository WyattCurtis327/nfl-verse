select
    team_key,
    team_name,
    conference,
    division,
    {{ sudm_meta_passthrough() }}
from {{ ref('dim_team') }}
