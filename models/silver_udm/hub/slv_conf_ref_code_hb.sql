select
    code_set,
    source_value,
    conformed_code,
    label,
    code_set || '||' || source_value as code_nk,
    {{ sudm_source_meta('seed', 'slv_seed_ref_code') }}
from {{ ref('slv_seed_ref_code') }}
