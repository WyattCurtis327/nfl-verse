{% macro sudm_meta_passthrough(alias=none) -%}
    {%- set p = alias ~ '.' if alias else '' -%}
    {{ p }}meta_source_system_code,
    {{ p }}meta_source_table,
    {{ p }}meta_load_ts
{%- endmacro %}

{% macro sudm_meta_agg(alias=none) -%}
    {%- set p = alias ~ '.' if alias else '' -%}
    any_value({{ p }}meta_source_system_code) as meta_source_system_code,
    any_value({{ p }}meta_source_table) as meta_source_table,
    max({{ p }}meta_load_ts) as meta_load_ts
{%- endmacro %}

{% macro sudm_greatest_load_ts(columns) -%}
greatest(
    {%- for col in columns -%}
        coalesce({{ col }}, timestamp '0001-01-01 00:00:00')
        {%- if not loop.last %}, {% endif -%}
    {%- endfor -%}
)
{%- endmacro %}
