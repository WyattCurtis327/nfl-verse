{{ config(enabled=var('has_schedules', false)) }}

select
    src.*,
    {{ sudm_source_meta('nfl', 'schedules') }}
from {{ source('nflverse', 'schedules') }} as src
