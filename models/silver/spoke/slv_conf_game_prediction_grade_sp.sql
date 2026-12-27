{{ config(enabled=var('has_prediction_grades', false)) }}

select src.*
from {{ ref('brz_model_prediction_grades') }} as src
