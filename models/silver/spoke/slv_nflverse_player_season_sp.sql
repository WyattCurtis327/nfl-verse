{{ config(enabled=var('has_rosters', false)) }}

select
    src.*
from {{ ref('brz_nflverse_rosters') }} as src
where gsis_id is not null
