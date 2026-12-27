{{ config(severity='error') }}

with relations as (
    select table_schema, table_name
    from information_schema.tables
    where table_schema in ('bronze', 'silver', 'gold', 'semantic')
      and (
            (table_schema = 'bronze' and table_name like 'brz_%')
         or (table_schema = 'silver' and (table_name like '%_hb' or table_name like '%_sp'))
         or (table_schema = 'gold' and (table_name like 'dim_%' or table_name like 'fact_%'))
         or (table_schema = 'semantic' and table_name like 'sem_%')
      )
),

missing as (
    select
        r.table_schema,
        r.table_name,
        'meta_load_ts' as missing_column
    from relations r
    left join information_schema.columns c
        on c.table_schema = r.table_schema
       and c.table_name = r.table_name
       and lower(c.column_name) = 'meta_load_ts'
    where c.column_name is null

    union all

    select
        r.table_schema,
        r.table_name,
        'meta_source_system_code' as missing_column
    from relations r
    left join information_schema.columns c
        on c.table_schema = r.table_schema
       and c.table_name = r.table_name
       and lower(c.column_name) = 'meta_source_system_code'
    where c.column_name is null

    union all

    select
        r.table_schema,
        r.table_name,
        'meta_source_table' as missing_column
    from relations r
    left join information_schema.columns c
        on c.table_schema = r.table_schema
       and c.table_name = r.table_name
       and lower(c.column_name) = 'meta_source_table'
    where c.column_name is null
)

select
    table_schema || '.' || table_name || ' missing ' || missing_column as violation
from missing
