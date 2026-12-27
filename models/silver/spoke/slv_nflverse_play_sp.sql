{{ config(enabled=var('has_pbp', false)) }}

select
    src.*,
    coalesce(play_type in ('pass', 'run'), false) as is_scrimmage_play
from {{ ref('brz_nflverse_pbp') }} as src
