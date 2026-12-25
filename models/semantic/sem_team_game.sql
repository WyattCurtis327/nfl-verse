{{ config(enabled=var('has_schedules', false)) }}

select
    *,
    lpad(cast(week as varchar), 2, '0') as week_label
from {{ ref('fact_team_game') }}
