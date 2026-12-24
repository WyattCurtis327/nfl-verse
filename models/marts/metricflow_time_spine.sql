{{ config(materialized='table') }}

select date_day
from generate_series(date '1999-08-01', date '2030-02-28', interval '1 day') as t(date_day)
