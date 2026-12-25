{{ config(enabled=var('has_prediction_grades', false)) }}

select src.*
from {{ ref('slv_model_prediction_grades') }} as src
