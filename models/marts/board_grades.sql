{{ config(enabled=var('has_prediction_grades', false)) }}

select * from {{ ref('prediction_grades') }}
