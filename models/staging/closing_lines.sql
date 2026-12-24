{{ config(enabled=var('has_closing_lines', false)) }}

select * from {{ source('nflverse', 'closing_lines') }}
