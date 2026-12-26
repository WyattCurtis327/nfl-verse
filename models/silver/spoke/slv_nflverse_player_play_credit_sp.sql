{{ config(enabled=var('has_pbp', false)) }}

select season, week, game_id, defteam as team, posteam as opponent,
       solo_tackle_1_player_id as player_id, solo_tackle_1_player_name as player_name,
       1 as solo_tackles, 0 as tackles_with_assist, 0 as assisted_tackles,
       0 as tackles_for_loss, 0 as tfl_yards, 0 as sacks, 0 as sack_yards,
       0 as qb_hits, 0 as interceptions, 0 as passes_defended,
       0 as fumbles_forced, 0 as fumbles_recovered, 0 as safeties, 0 as touchdowns
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where solo_tackle_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       solo_tackle_2_player_id, solo_tackle_2_player_name,
       1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where solo_tackle_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       tackle_with_assist_1_player_id, tackle_with_assist_1_player_name,
       0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where tackle_with_assist_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       tackle_with_assist_2_player_id, tackle_with_assist_2_player_name,
       0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where tackle_with_assist_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       assist_tackle_1_player_id, assist_tackle_1_player_name,
       0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where assist_tackle_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       assist_tackle_2_player_id, assist_tackle_2_player_name,
       0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where assist_tackle_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       assist_tackle_3_player_id, assist_tackle_3_player_name,
       0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where assist_tackle_3_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       assist_tackle_4_player_id, assist_tackle_4_player_name,
       0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where assist_tackle_4_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       tackle_for_loss_1_player_id, tackle_for_loss_1_player_name,
       0, 0, 0, 1, -coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where tackle_for_loss_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       tackle_for_loss_2_player_id, tackle_for_loss_2_player_name,
       0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where tackle_for_loss_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       sack_player_id, sack_player_name,
       0, 0, 0, 0, 0, 1, -coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where sack_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       half_sack_1_player_id, half_sack_1_player_name,
       0, 0, 0, 0, 0, 0.5, -0.5 * coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where half_sack_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       half_sack_2_player_id, half_sack_2_player_name,
       0, 0, 0, 0, 0, 0.5, -0.5 * coalesce(yards_gained, 0), 0, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where half_sack_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       qb_hit_1_player_id, qb_hit_1_player_name,
       0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where qb_hit_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       qb_hit_2_player_id, qb_hit_2_player_name,
       0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where qb_hit_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       interception_player_id, interception_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0,
       case when coalesce(touchdown, 0) = 1 and td_player_id = interception_player_id then 1 else 0 end
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where interception_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       pass_defense_1_player_id, pass_defense_1_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where pass_defense_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       pass_defense_2_player_id, pass_defense_2_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where pass_defense_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       forced_fumble_player_1_player_id, forced_fumble_player_1_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where forced_fumble_player_1_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       forced_fumble_player_2_player_id, forced_fumble_player_2_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where forced_fumble_player_2_player_id is not null and defteam is not null

union all
select season, week, game_id, defteam, posteam,
       fumble_recovery_1_player_id, fumble_recovery_1_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0,
       case when coalesce(touchdown, 0) = 1 and td_player_id = fumble_recovery_1_player_id then 1 else 0 end
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where fumble_recovery_1_player_id is not null
  and defteam is not null
  and fumble_recovery_1_team = defteam

union all
select season, week, game_id, defteam, posteam,
       fumble_recovery_2_player_id, fumble_recovery_2_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0,
       case when coalesce(touchdown, 0) = 1 and td_player_id = fumble_recovery_2_player_id then 1 else 0 end
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where fumble_recovery_2_player_id is not null
  and defteam is not null
  and fumble_recovery_2_team = defteam

union all
select season, week, game_id, defteam, posteam,
       safety_player_id, safety_player_name,
       0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0
,
       meta_source_system_code, meta_source_table, meta_load_ts
from {{ ref('slv_nflverse_play_sp') }}
where safety_player_id is not null and defteam is not null
