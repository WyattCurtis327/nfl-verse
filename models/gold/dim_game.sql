{{ config(enabled=var('has_schedules', false)) }}

select *
from {{ ref('slv_conf_game_hb') }}
