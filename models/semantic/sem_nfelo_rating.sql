{{ config(enabled=var('has_nfelo_ratings', false)) }}

select *
from {{ ref('fact_nfelo_rating') }}
