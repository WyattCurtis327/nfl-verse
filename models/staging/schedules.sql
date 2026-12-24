{{ config(enabled=var('has_schedules', false)) }}

select * from {{ source('nflverse', 'schedules') }}
