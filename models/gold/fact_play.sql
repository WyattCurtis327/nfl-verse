{{ config(enabled=var('has_pbp', false)) }}

select *
from {{ ref('slv_nflverse_play_sp') }}
