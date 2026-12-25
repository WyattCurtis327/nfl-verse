{% macro sudm_source_meta(system_code, table_name) -%}
    '{{ system_code }}' as meta_source_system_code,
    '{{ table_name }}' as meta_source_table,
    current_timestamp as meta_load_ts
{%- endmacro %}
