{{ config(enabled=var('has_prediction_grades', false)) }}

select *
from {{ ref('slv_conf_game_prediction_grade_sp') }}
