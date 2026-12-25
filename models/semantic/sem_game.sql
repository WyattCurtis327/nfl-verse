{{ config(enabled=var('has_schedules', false)) }}

select *
from {{ ref('dim_game') }}
