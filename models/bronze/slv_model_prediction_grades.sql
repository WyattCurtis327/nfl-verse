{{ config(enabled=var('has_prediction_grades', false)) }}

select
    src.*,
    {{ sudm_source_meta('model', 'prediction_grades') }}
from {{ source('nflverse', 'prediction_grades') }} as src
