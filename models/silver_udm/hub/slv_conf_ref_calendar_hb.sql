{{ config(materialized='table') }}

select
    date_day,
    extract(year from date_day) as calendar_year,
    extract(month from date_day) as calendar_month,
    extract(day from date_day) as calendar_day,
    {{ sudm_source_meta('sudm', 'calendar') }}
from generate_series(date '1999-08-01', date '2030-02-28', interval '1 day') as t(date_day)
