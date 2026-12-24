{{ config(enabled=var('has_prediction_grades', false)) }}

select * from {{ source('nflverse', 'prediction_grades') }}
