{{ config(enabled=var('has_nfelo_ratings', false)) }}

select *
from {{ ref('slv_nfelo_rating_sp') }}
