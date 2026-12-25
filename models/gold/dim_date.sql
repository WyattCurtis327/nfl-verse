select
    date_day,
    calendar_year,
    calendar_month,
    calendar_day,
    {{ sudm_meta_passthrough() }}
from {{ ref('slv_conf_ref_calendar_hb') }}
