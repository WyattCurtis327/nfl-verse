{{ config(enabled=var('has_rosters', false)) }}

select
    gsis_id as player_id,
    any_value(full_name) as full_name,
    any_value(position) as position,
    {{ sudm_meta_agg() }}
from {{ ref('slv_nflverse_rosters') }}
where gsis_id is not null
group by gsis_id
