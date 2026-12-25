select
    team_key,
    team_name,
    conference,
    division,
    {{ sudm_meta_passthrough() }}
from {{ ref('slv_conf_team_hb') }}
