{{ config(enabled=var('has_prediction_grades', false)) }}

select *
from {{ ref('fact_prediction_grade') }}
