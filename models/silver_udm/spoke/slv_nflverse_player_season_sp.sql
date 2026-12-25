{{ config(enabled=var('has_rosters', false)) }}

select
    src.*
from {{ ref('slv_nflverse_rosters') }} as src
where gsis_id is not null
