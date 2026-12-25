"""Turn pass-by-pass match events into playing style tables.

Usage: python pipeline/style/build_style.py RAW_DIR OUT_DIR [--since 2020] [--events]

RAW_DIR holds the files from download_style.py. OUT_DIR gets, for every competition:
  team_match.parquet    one row per team per game
  player_match.parquet  one row per player per game
  shots.parquet         one row per shot, with the attack that led to it
  sequences.parquet     one row per spell of possession
  zones.parquet         touches and defensive actions on a 12 x 10 grid
  events/*.parquet      every action (this season only, with --events)

Pitch: x 0 = own goal line, 100 = opponent's. y 0 = the team's right side, 100 = its left. Both teams attack left to right.
A missing number is blank, never zero. See STYLE_DATA.md for what every column means.
"""
import argparse, json, sys, time
from pathlib import Path
import duckdb

ap = argparse.ArgumentParser(); ap.add_argument("raw", type=Path); ap.add_argument("out", type=Path)
ap.add_argument("--since", type=int, default=2020); ap.add_argument("--events", action="store_true"); a = ap.parse_args()
CLUBS = json.loads((Path(__file__).parent / "club_ids.json").read_text(encoding="utf-8"))
COMPS = sorted(p.stem[7:] for p in a.raw.glob("events_*.parquet"))
TABLES = ("team_match", "player_match", "shots", "sequences", "zones")
for t in (*TABLES, "events"): (a.out / t).mkdir(parents=True, exist_ok=True)

Q = lambda n: f"contains(qualifier_json, '\"{n}\":')"
PREP = f"""
create or replace temp table fx as
  select match_id, season, competition, left(match_date, 10) as date, try_cast(match_week as int) as matchday,
         home_team_id, away_team_id, home_team, away_team, try_cast(home_score as int) as hs, try_cast(away_score as int) as aws
  from read_parquet('{{raw}}/opta_fixtures.parquet')
  where competition = '{{comp}}' and match_status = 'Played' and try_cast(left(season, 4) as int) >= {{since}}
  qualify row_number() over (partition by match_id order by match_date desc) = 1;
create or replace temp table ev as
  select e.match_id, e.event_id, e.period_id as period, e.minute, e.second, e.minute * 60 + e.second as t, e.type_id, e.team_id, e.player_id, e.player_name,
         e.x, e.y, nullif(e.end_x, 0) as end_x, case when e.end_x <> 0 or e.end_y <> 0 then e.end_y end as end_y, e.outcome,
         {Q(1)} as q_long, {Q(2)} as q_cross, {Q(4)} as q_through, {Q(5)} as q_fk, {Q(6)} as q_corner, {Q(9)} as q_pen, {Q(23)} as q_break,
         {Q(28)} as q_own, {Q(107)} as q_throw, {Q(124)} as q_goalkick, {Q(123)} as q_kthrow, {Q(210)} as q_key, {Q(211)} as q_overrun, {Q(279)} as q_kickoff,
         row_number() over (partition by e.match_id order by e.period_id, e.minute, e.second, e.file_row_number) as n
  from read_parquet('{{raw}}/events_{{comp}}.parquet', file_row_number = true) e semi join fx using (match_id)
  where e.period_id between 1 and 4 and e.type_id in (1,2,3,4,7,8,10,11,12,13,14,15,16,41,42,44,45,49,50,51,52,54,55,56,59,61,74);
create or replace temp table sx as
  select match_id, event_id, any_value(xg) as xg, any_value(situation) as situation, any_value(body_part) as body_part, any_value(big_chance) as big_chance
  from read_parquet('{{raw}}/opta_shot_events.parquet') where competition = '{{comp}}' group by all;
"""
# A spell of possession changes hands when the other team makes a controlled action. A restart always begins a new one.
THIN = """
create or replace temp table thin as      -- games whose feed is cut short: too few passes or no final whistle
  select match_id from ev group by 1 having count(*) filter (type_id = 1) < 250 or max(minute) < 80 or count(distinct team_id) < 2;
delete from ev where match_id in (select match_id from thin);
delete from fx where match_id not in (select match_id from ev);
"""
SEQ = """
create or replace temp table ball as
  select *, case when type_id in (13,14,15,16) and q_pen then 'penalty' when q_corner then 'corner' when q_fk then 'free kick' when q_throw then 'throw-in'
                 when q_goalkick then 'goal kick' when q_kickoff then 'kick-off' end as restart
  from ev where type_id in (1,2,3,13,14,15,16,42,49,50,52,11) and not (type_id = 16 and q_own) and not (type_id = 11 and outcome = 0);
create or replace temp table sq as
  select *, sum(new) over (partition by match_id order by n) as seq from (
    select *, case when restart is not null or team_id is distinct from lag(team_id) over w or period is distinct from lag(period) over w then 1 else 0 end as new,
           team_id is distinct from lag(team_id) over w and period = lag(period) over w as won
    from ball window w as (partition by match_id order by n));
create or replace temp table seqs as
  select match_id, seq, any_value(team_id) as team_id, any_value(period) as period, min(t) as t0, max(t) as t1, min(n) as n0, max(n) as n1,
         coalesce(arg_min(restart, n), 'open play') as start_type, bool_or(won and new = 1) and arg_min(restart, n) is null as won_ball,
         arg_min(x, n) as start_x, arg_min(y, n) as start_y, arg_max(coalesce(end_x, x), n) as end_x,
         count(*) filter (type_id = 1 and outcome = 1) as passes, count(*) filter (type_id in (13,14,15,16)) as shots, count(*) filter (type_id = 16) as goals,
         min(t) filter (type_id in (13,14,15,16) or x >= 83 and y between 21.1 and 78.9) as t_box
  from sq group by 1, 2;
create or replace temp table kp as      -- each pass that set up a shot, and that shot
  select * from (select match_id, team_id, player_id, player_name, n, q_key, t, type_id,
      min(case when type_id in (13,14,15,16) then n end) over w as shot_n, arg_min(case when type_id in (13,14,15,16) then t end, case when type_id in (13,14,15,16) then n end) over w as shot_t
    from ev where type_id in (1, 13,14,15,16) and not (type_id = 16 and q_own) window w as (partition by match_id, team_id order by n rows between 1 following and unbounded following))
  where type_id = 1 and q_key qualify shot_n is null or row_number() over (partition by match_id, shot_n order by n desc) = 1;
create or replace temp table sh as
  select s.match_id, s.event_id, s.seq, s.n, s.period, s.minute, s.second, s.t, s.team_id, s.player_id, s.player_name, s.x, s.y, sx.xg,
         case when s.q_pen then 'penalty' when s.q_break then 'counter' when sx.situation = 'Corner' then 'corner' when sx.situation = 'SetPiece' then 'set piece' else 'open play' end as situation,
         sx.body_part, sx.big_chance, case s.type_id when 13 then 'missed' when 14 then 'woodwork' when 15 then 'saved or blocked' else 'goal' end as outcome,
         q.start_type as attack_start_type, q.start_x as attack_start_x, s.t - q.t0 as attack_seconds,
         count(*) filter (b.type_id = 1 and b.outcome = 1) as passes_before,
         any_value(k.player_name) as assist_player, any_value(k.player_id) as assist_player_id
  from sq s join seqs q using (match_id, seq) left join sx using (match_id, event_id)
       left join sq b on b.match_id = s.match_id and b.seq = s.seq and b.n < s.n
       left join kp k on k.match_id = s.match_id and k.shot_n = s.n
  where s.type_id in (13,14,15,16) group by all;
"""
TEAM = """
create or replace temp table sides as
  select match_id, home_team_id as team_id, away_team_id as opp_id, 'home' as venue, home_team as nm, away_team as onm, hs as gf, aws as ga from fx
  union all select match_id, away_team_id, home_team_id, 'away', away_team, home_team, aws, hs from fx;
create or replace temp table g as      -- goals in time order, for the score at every moment
  select match_id, t, period, case when q_own then (select opp_id from sides s where s.match_id = ev.match_id and s.team_id = ev.team_id) else team_id end as team_id
  from ev where type_id = 16;
create or replace temp table clock as select match_id, period, min(t) as a, max(t) as b from ev group by all;
create or replace temp table lead as      -- stretches of play and who was ahead
  select match_id, team_id, coalesce(sum(b - a) filter (d > 0), 0) / 60.0 as minutes_ahead, coalesce(sum(b - a) filter (d = 0), 0) / 60.0 as minutes_level, coalesce(sum(b - a) filter (d < 0), 0) / 60.0 as minutes_behind from (
    select s.match_id, s.team_id, c.a0 as a, c.b0 as b,
           (select count(*) filter (g.team_id = s.team_id) - count(*) filter (g.team_id <> s.team_id) from g where g.match_id = s.match_id and (g.period < c.period or g.period = c.period and g.t <= c.a0)) as d
    from sides s join (
      select match_id, period, p as a0, lead(p) over (partition by match_id, period order by p) as b0 from (
        select match_id, period, a as p from clock union select match_id, period, b from clock union select match_id, period, t from g)) c using (match_id)
    where c.b0 is not null) group by all;
create or replace temp table m1 as
  select match_id, team_id,
    count(*) filter (type_id = 1 and not q_cross and not q_throw) as passes, count(*) filter (type_id = 1 and outcome = 1 and not q_cross and not q_throw) as passes_completed,
    count(*) filter (type_id = 1 and q_long and not q_cross and not q_throw) as long_balls, count(*) filter (type_id = 1 and q_cross and not q_corner and not q_fk) as crosses,
    count(*) filter (type_id = 1 and q_through) as through_balls,
    count(*) filter (type_id = 1 and not q_throw and not q_cross and x >= 66.7) as final_third_passes, count(*) filter (type_id = 1 and not q_throw and not q_cross and end_x >= 66.7 and x < 66.7 and outcome = 1) as final_third_entries,
    count(*) filter (type_id = 1 and outcome = 1 and end_x - x >= 10 and x >= 40 and not q_throw and not q_corner) as progressive_passes,
    count(*) filter (type_id = 1 and outcome = 1 and end_x >= 83 and end_y between 21.1 and 78.9 and not (x >= 83 and y between 21.1 and 78.9)) as passes_into_box,
    avg(sqrt(((end_x - x) * 1.05) ** 2 + ((end_y - y) * .68) ** 2)) filter (type_id = 1 and not q_throw and not q_cross) as avg_pass_metres,
    sum(sqrt(((end_x - x) * 1.05) ** 2 + ((end_y - y) * .68) ** 2)) filter (type_id = 1 and not q_throw and not q_cross) as pass_metres_total, count(*) filter (type_id = 1 and not q_throw and not q_cross and end_x - x >= 5) as forward_passes,
    avg((end_x - x >= 5)::int) filter (type_id = 1 and not q_throw and not q_cross) as forward_pass_share,
    count(*) filter (touch and x >= 66.7 and y < 33.3) as final_third_right_touches, count(*) filter (touch and x >= 66.7 and y between 33.3 and 66.7) as final_third_centre_touches, count(*) filter (touch and x >= 66.7 and y > 66.7) as final_third_left_touches,
    avg((y < 33.3)::int) filter (touch and x >= 66.7) as final_third_right_share, avg((y between 33.3 and 66.7)::int) filter (touch and x >= 66.7) as final_third_centre_share,
    avg((y > 66.7)::int) filter (touch and x >= 66.7) as final_third_left_share,
    count(*) filter (q_goalkick) as goal_kicks, count(*) filter (q_goalkick and q_long) as goal_kicks_long,
    count(*) filter (touch) as touches, count(*) filter (touch and x >= 83 and y between 21.1 and 78.9) as touches_opp_box, count(*) filter (touch and x >= 66.7) as touches_final_third,
    avg(x) filter (touch) as avg_touch_x, count(*) filter (type_id = 3 and not q_overrun) as take_ons, count(*) filter (type_id = 3 and outcome = 1) as take_ons_won,
    count(*) filter (type_id = 7) as tackles, count(*) filter (type_id = 7 and outcome = 1) as tackles_won, count(*) filter (type_id = 8) as interceptions, count(*) filter (type_id = 12) as clearances,
    count(*) filter (type_id = 4 and outcome = 0) as fouls, count(*) filter (type_id in (49, 52) or type_id = 11 and outcome = 1) as recoveries,
    count(*) filter (outcome = 1 and type_id in (3, 4, 44, 54) or type_id = 7) as duels_won, count(*) filter (type_id in (3, 4, 7, 44, 45, 50, 54)) as duels,
    count(*) filter (type_id = 44 and outcome = 1) as aerials_won, count(*) filter (type_id = 44) as aerials,
    count(*) filter (type_id = 55) as offsides_won, avg(x) filter (type_id = 55) as offside_line_x,
    count(*) filter (type_id = 1 and x < 60 and not q_throw and not q_goalkick) as passes_own_60,
    count(*) filter (def and x > 40) as def_actions_high, count(*) filter (def) as def_actions, avg(x) filter (def) as avg_def_action_x, count(*) filter (type_id in (7, 8, 49) and outcome = 1) as ball_wins, median(x) filter (type_id in (7, 8, 49) and outcome = 1) as ball_win_x,
    count(*) filter (type_id in (7, 8, 49) and outcome = 1 and x >= 66.7) as ball_wins_final_third,
    count(*) filter (type_id = 51) as errors
  from (select *, type_id in (1,2,3,7,8,10,11,12,13,14,15,16,41,42,49,50,52,54,61,74) and not (type_id = 16 and q_own) as touch, type_id in (7, 8, 45) or type_id = 4 and outcome = 0 as def from ev) group by all;
create or replace temp table m2 as
  select match_id, team_id, count(*) as shots, sum(xg) as xg, count(*) - count(xg) as shots_without_xg, coalesce(sum(xg) filter (situation <> 'penalty'), 0) as npxg,
    coalesce(sum(xg) filter (situation in ('corner', 'set piece')), 0) as set_piece_xg, coalesce(sum(xg) filter (situation = 'corner'), 0) as corner_xg, coalesce(sum(xg) filter (situation = 'counter'), 0) as counter_xg,
    count(*) filter (situation = 'counter') as counter_shots, count(*) filter (situation = 'penalty') as penalties, count(*) filter (x >= 83 and y between 21.1 and 78.9) as shots_in_box, count(*) filter (big_chance) as big_chances,
    count(*) filter (body_part = 'Head') as headed_shots, avg(sqrt(((100 - x) * 1.05) ** 2 + ((50 - y) * .68) ** 2)) filter (situation <> 'penalty') as avg_shot_metres,
    avg(passes_before) filter (attack_start_type <> 'penalty') as passes_before_shot, avg(passes_before) filter (outcome = 'goal' and attack_start_type <> 'penalty') as passes_before_goal,
    sum(passes_before) filter (attack_start_type <> 'penalty') as passes_before_shot_total, count(*) filter (attack_start_type <> 'penalty') as shots_not_penalty,
    sum(passes_before) filter (outcome = 'goal' and attack_start_type <> 'penalty') as passes_before_goal_total, count(*) filter (outcome = 'goal' and attack_start_type <> 'penalty') as goals_not_penalty,
    sum(passes_before) filter (outcome = 'goal' and situation in ('open play', 'counter')) as passes_before_open_play_goal_total, count(*) filter (outcome = 'goal' and situation in ('open play', 'counter')) as goals_from_open_play,
    sum(attack_seconds) filter (outcome = 'goal' and situation in ('open play', 'counter')) as seconds_before_open_play_goal_total
  from sh group by all;
create or replace temp table m3 as
  select match_id, team_id, count(*) as sequences, avg(passes) as passes_per_sequence, count(*) filter (passes >= 10) as sequences_10_passes, sum(passes) as sequence_passes_total, sum(t1 - t0) / 60.0 as minutes_on_ball,
    sum((end_x - start_x) * 1.05) filter (start_type = 'open play' and t1 - t0 >= 3 and passes >= 3) as upfield_metres_total, sum(t1 - t0) filter (start_type = 'open play' and t1 - t0 >= 3 and passes >= 3) as upfield_seconds_total,
    sum((end_x - start_x) * 1.05) filter (start_type = 'open play' and t1 - t0 >= 3 and passes >= 3) / sum(t1 - t0) filter (start_type = 'open play' and t1 - t0 >= 3 and passes >= 3) as upfield_metres_per_second,
    count(*) filter (won_ball and start_x >= 61.9) as high_turnovers, count(*) filter (won_ball and start_x >= 61.9 and shots > 0) as high_turnover_shots,
    count(*) filter (won_ball and start_x < 50) as own_half_wins, count(*) filter (won_ball and start_x < 50 and t_box - t0 <= 15) as fast_attacks, count(*) filter (won_ball and start_x < 50 and shots > 0 and t_box - t0 <= 15) as fast_attack_shots,
    avg(start_x) filter (start_type = 'open play') as avg_start_x
  from seqs group by all;
create or replace temp table fm as select match_id, team_id, any_value(team_formation) as formation from read_parquet('{raw}/opta_player_stats.parquet') where competition = '{comp}' group by all;
create or replace temp table tm as
  select s.match_id, fx.season, fx.date, fx.competition, fx.matchday, s.team_id, s.opp_id, s.nm, s.onm, s.venue, s.gf as goals, s.ga as goals_against,
    f.formation, (select sum(b - a) / 60.0 from clock c where c.match_id = s.match_id) as match_minutes, l.minutes_ahead, l.minutes_level, l.minutes_behind,
    100.0 * m1.passes / (m1.passes + o.passes) as possession, 1.0 * m1.touches_final_third / nullif(m1.touches_final_third + o.touches_final_third, 0) as field_tilt,
    1.0 * o.passes_own_60 / nullif(m1.def_actions_high, 0) as ppda, o.passes_own_60 as opp_passes_own_60, o.touches_final_third as opp_touches_final_third, m1.* exclude (match_id, team_id, passes_own_60), m2.* exclude (match_id, team_id), m3.* exclude (match_id, team_id)
  from sides s join fx using (match_id) join m1 using (match_id, team_id) join m1 o on o.match_id = s.match_id and o.team_id = s.opp_id
    left join m2 on m2.match_id = s.match_id and m2.team_id = s.team_id left join m3 on m3.match_id = s.match_id and m3.team_id = s.team_id
    left join lead l on l.match_id = s.match_id and l.team_id = s.team_id left join fm f on f.match_id = s.match_id and f.team_id = s.team_id;
"""
PLAYER = """
create or replace temp table lu as
  select match_id, player_id, team_id, any_value(player_name) as player, any_value(position) as position, any_value(position_side) as position_side, bool_or(is_starter) as starter, max(minutes_played) as minutes
  from read_parquet('{raw}/opta_lineups.parquet') where competition = '{comp}' group by all;
create or replace temp table pm as
  select l.match_id, fx.season, fx.date, fx.competition, l.team_id, l.player_id, l.player, l.position, l.position_side, l.starter, l.minutes,
    p.* exclude (match_id, player_id), coalesce(s.goals, 0) as goals, coalesce(s.shots, 0) as shots, case when s.shots is null then 0 else s.xg end as xg, case when s.shots is null then 0 else s.npxg end as npxg, coalesce(k.key_passes, 0) as key_passes, coalesce(b.assists, 0) as assists, coalesce(k.xa, 0) as xa
  from lu l join fx using (match_id)
  join (select match_id, player_id, count(*) filter (type_id not in (4, 44, 45, 51, 55, 56, 59)) as touches, count(*) filter (type_id = 1 and not q_cross and not q_throw) as passes, count(*) filter (type_id = 1 and outcome = 1 and not q_cross and not q_throw) as passes_completed,
      count(*) filter (type_id = 1 and outcome = 1 and end_x - x >= 10 and x >= 40 and not q_throw and not q_corner) as progressive_passes, count(*) filter (type_id = 3 and not q_overrun) as take_ons, count(*) filter (type_id = 3 and outcome = 1) as take_ons_won,
      count(*) filter (type_id = 7) as tackles, count(*) filter (type_id = 8) as interceptions, count(*) filter (type_id = 49) as recoveries,
      avg(x) filter (type_id not in (4, 44, 45, 51, 55, 56, 59) and not q_throw and not q_corner and not q_fk) as avg_x, avg(y) filter (type_id not in (4, 44, 45, 51, 55, 56, 59) and not q_throw and not q_corner and not q_fk) as avg_y
    from ev group by all) p using (match_id, player_id)
  left join (select match_id, player_id, count(*) as shots, count(*) filter (outcome = 'goal') as goals, sum(xg) as xg, coalesce(sum(xg) filter (situation <> 'penalty'), 0) as npxg from sh group by all) s using (match_id, player_id)
  left join (select kp.match_id, kp.player_id, count(*) as key_passes, sum(case when shot_t - kp.t <= 20 then sh.xg end) as xa from kp left join sh on sh.match_id = kp.match_id and sh.n = kp.shot_n group by all) k using (match_id, player_id)
  left join (select match_id, player_id, max(try_cast("goalAssist" as int)) as assists from read_parquet('{raw}/opta_player_stats.parquet') where competition = '{comp}' group by all) b using (match_id, player_id);
create or replace temp table zn as
  select match_id, team_id, kind, least(floor(greatest(x, 0) / 100 * 12), 11)::int + 1 as zone_x, least(floor(greatest(y, 0) / 10), 9)::int + 1 as zone_y, count(*) as n from (
    select match_id, team_id, x, y, 'touch' as kind from ev where type_id in (1,2,3,7,8,10,11,12,13,14,15,16,41,42,49,50,52,54,61,74) and not (type_id = 16 and q_own)
    union all select match_id, team_id, x, y, 'defensive action' from ev where type_id in (7, 8, 45, 12, 49) or type_id = 4 and outcome = 0) group by all;
"""


def named(con, table, cols="*"):
    """Club names as in the workbook for the 36 clubs, the source's name for everyone else."""
    return f"select n.name as team, n.club as in_league_phase, d.* from {table} d left join names n using (team_id)"


def main():
    con = duckdb.connect(); con.sql("set preserve_insertion_order = false"); con.sql("set memory_limit = '11GB'"); con.sql("set temp_directory = '/tmp/duck'")
    con.sql("create table clubs (team_id varchar, club varchar)"); con.executemany("insert into clubs values (?, ?)", list(CLUBS.items()))
    for comp in COMPS:
        t = time.time()
        for block in (PREP, THIN, SEQ, TEAM, PLAYER): con.sql(block.replace("{raw}", str(a.raw)).replace("{comp}", comp).replace("{since}", str(a.since)))
        con.sql("create or replace temp table names as select team_id, coalesce(any_value(club), translate(strip_accents(any_value(nm)), 'øØłŁıəƏđĐæÆ', 'oOlLieEdDaA')) as name, any_value(club) is not null as club from sides left join clubs using (team_id) group by 1")
        save = lambda sql, name: con.sql(f"copy ({sql}) to '{a.out / name / (comp + '.parquet')}' (format parquet, compression zstd)")
        save("select t.match_id, season, date, competition, matchday, n.name as team, o.name as opponent, n.club as team_in_ucl36, venue, t.* exclude (match_id, season, date, competition, matchday, team_id, opp_id, nm, onm, venue) from tm t join names n using (team_id) join names o on o.team_id = t.opp_id", "team_match")
        save("select p.match_id, season, date, competition, n.name as team, n.club as team_in_ucl36, p.* exclude (match_id, season, date, competition, team_id) from pm p join names n using (team_id)", "player_match")
        meta = "f.season, f.date, f.competition, n.name as team, n.club as team_in_ucl36"
        save(f"select h.match_id, {meta}, h.* exclude (match_id, team_id, seq, n, t) from sh h join fx f using (match_id) join names n using (team_id)", "shots")
        save(f"select q.match_id, {meta}, q.seq, period, start_type, won_ball, round(t0 / 60.0, 2) as start_minute, t1 - t0 as seconds, start_x, start_y, end_x, passes, shots, goals, t_box - t0 as seconds_to_box from seqs q join fx f using (match_id) join names n using (team_id)", "sequences")
        save(f"select z.match_id, {meta}, kind, zone_x, zone_y, z.n from zn z join fx f using (match_id) join names n using (team_id)", "zones")
        if a.events:
            latest = "season in ('2026-2027', '2026')"
            save(f"""select e.match_id, {meta}, e.period, e.minute, e.second, e.n as order_in_match, player_id, player_name as player, type_id,
              case type_id when 1 then 'pass' when 2 then 'offside pass' when 3 then 'take-on' when 4 then 'foul' when 7 then 'tackle' when 8 then 'interception' when 10 then 'save' when 11 then 'claim' when 12 then 'clearance'
                when 13 then 'shot' when 14 then 'shot' when 15 then 'shot' when 16 then 'goal' when 41 then 'punch' when 42 then 'good skill' when 44 then 'aerial' when 45 then 'beaten by take-on' when 49 then 'recovery' when 50 then 'dispossessed'
                when 51 then 'error' when 52 then 'keeper pick-up' when 54 then 'smother' when 55 then 'offside won' when 56 then 'shield' when 59 then 'keeper sweeper' when 61 then 'touch' when 74 then 'blocked pass' end as type,
              outcome, x, y, e.end_x, e.end_y, q_long as long_ball, q_cross as is_cross, q_through as through_ball, q_corner as corner, q_fk as free_kick, q_throw as throw_in, q_goalkick as goal_kick, q_key as key_pass, q_own as own_goal
              from ev e join fx f using (match_id) join names n using (team_id) where f.{latest} order by match_id, order_in_match""", "events")
        n = con.sql("select count(*), count(distinct match_id), (select count(*) from thin) from tm").fetchall()[0]
        print(f"{comp}: {n[1]} games, {n[2]} left out as incomplete, {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__": main()
