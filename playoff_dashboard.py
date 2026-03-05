import json
import math
import random
from datetime import datetime, timedelta, date
from collections import defaultdict
import streamlit as st
from database import execute_query


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------

def get_playoff_config(league_id):
    rows = execute_query("""
        SELECT config_id, league_id, bracket_format, num_teams_in, num_byes,
               is_doubleheader, playoff_date, playoff_rink_id, start_time, slot_minutes,
               randomize_time, randomize_rink, available_times, available_rink_ids
        FROM playoff_configs
        WHERE league_id = :lid
        ORDER BY created_at DESC
        LIMIT 1
    """, {"lid": league_id}, fetch=True)
    if not rows:
        return None
    r = rows[0]
    return {
        "config_id": r[0], "league_id": r[1], "bracket_format": r[2],
        "num_teams_in": r[3], "num_byes": r[4], "is_doubleheader": r[5],
        "playoff_date": r[6], "playoff_rink_id": r[7], "start_time": r[8],
        "slot_minutes": r[9],
        "randomize_time": r[10], "randomize_rink": r[11],
        "available_times": r[12], "available_rink_ids": r[13],
    }


def save_bracket_config(league_id, bracket_format, num_teams_in, num_byes, is_doubleheader):
    existing = get_playoff_config(league_id)
    if existing is None:
        execute_query("""
            INSERT INTO playoff_configs
                (league_id, bracket_format, num_teams_in, num_byes, is_doubleheader)
            VALUES (:lid, :fmt, :nt, :nb, :dh)
        """, {
            "lid": league_id, "fmt": bracket_format,
            "nt": int(num_teams_in), "nb": int(num_byes), "dh": is_doubleheader,
        })
    else:
        bracket_check = execute_query("""
            SELECT COUNT(*) FROM playoff_brackets WHERE config_id = :cid
        """, {"cid": existing["config_id"]}, fetch=True)
        if bracket_check and bracket_check[0][0] > 0:
            st.warning("⚠️ Bracket already generated. Bracket settings cannot be changed.")
            return
        execute_query("""
            UPDATE playoff_configs
            SET bracket_format = :fmt, num_teams_in = :nt, num_byes = :nb, is_doubleheader = :dh
            WHERE config_id = :cid
        """, {
            "fmt": bracket_format, "nt": int(num_teams_in), "nb": int(num_byes),
            "dh": is_doubleheader, "cid": existing["config_id"],
        })


def save_schedule_config(league_id, playoff_date, rink_id, start_time, slot_minutes,
                         randomize_time, randomize_rink, available_times_json, available_rink_ids_json):
    existing = get_playoff_config(league_id)
    if existing is None:
        st.error("No playoff config found. Save bracket config first.")
        return
    execute_query("""
        UPDATE playoff_configs
        SET playoff_date = :pd, playoff_rink_id = :rid, start_time = :st, slot_minutes = :sm,
            randomize_time = :rt, randomize_rink = :rr,
            available_times = :at, available_rink_ids = :ari
        WHERE config_id = :cid
    """, {
        "pd": playoff_date, "rid": rink_id, "st": start_time, "sm": int(slot_minutes),
        "rt": randomize_time, "rr": randomize_rink,
        "at": available_times_json, "ari": available_rink_ids_json,
        "cid": existing["config_id"],
    })


def get_seeded_teams(league_id, n):
    rows = execute_query("""
        SELECT t.team_id, t.team_name,
               COALESCE(s.points, 0) AS points,
               COALESCE(s.goal_diff, 0) AS goal_diff
        FROM teams t
        LEFT JOIN standings s ON s.team_id = t.team_id
        WHERE t.league_id = :lid
        ORDER BY COALESCE(s.points, 0) DESC, COALESCE(s.goal_diff, 0) DESC
        LIMIT :n
    """, {"lid": league_id, "n": n}, fetch=True)
    return [
        {"seed": i + 1, "team_id": r[0], "team_name": r[1],
         "points": r[2], "goal_diff": r[3]}
        for i, r in enumerate(rows)
    ]


# ---------------------------------------------------------------------------
# Time-slot helper
# ---------------------------------------------------------------------------

def _compute_time_slot(base_str, idx, minutes):
    if not base_str:
        return ""
    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
        try:
            t = datetime.strptime(base_str.strip(), fmt)
            break
        except ValueError:
            pass
    else:
        return base_str
    t = t + timedelta(minutes=idx * minutes)
    return t.strftime("%-I:%M %p")


# ---------------------------------------------------------------------------
# Bracket generation — standard
# ---------------------------------------------------------------------------

def generate_standard_bracket(config_id, league_id, seeded_teams, num_byes,
                               bracket_side="main"):
    participants = seeded_teams[num_byes:]
    n = len(participants)
    if n < 2:
        st.error("Not enough non-bye participants to generate a bracket.")
        return

    num_teams_in = len(seeded_teams)
    total_rounds = max(1, math.ceil(math.log2(num_teams_in)))

    matchup_ids = {}  # (round, position) -> matchup_id

    # --- Round 1: pair participants ---
    r1_count = n // 2
    for i in range(r1_count):
        home = participants[i]
        away = participants[n - 1 - i]
        pos = i + 1
        mid = execute_query("""
            INSERT INTO playoff_brackets
                (league_id, config_id, bracket_side, round_number, matchup_position,
                 home_seed, away_seed, home_team_id, away_team_id, is_bye)
            VALUES (:lid, :cid, :side, 1, :pos, :hs, :as_, :htid, :atid, FALSE)
            RETURNING matchup_id
        """, {
            "lid": league_id, "cid": config_id, "side": bracket_side,
            "pos": pos, "hs": home["seed"], "as_": away["seed"],
            "htid": home["team_id"], "atid": away["team_id"],
        }, returning=True)
        matchup_ids[(1, pos)] = mid

    # --- Pre-create subsequent rounds ---
    prev_count = r1_count
    for r in range(2, total_rounds + 1):
        if r == 2:
            # Round 2 must accommodate R1 winners + bye seeds
            teams_entering_r2 = prev_count + num_byes
            curr_count = math.ceil(teams_entering_r2 / 2)
        else:
            curr_count = math.ceil(prev_count / 2)
        for pos in range(1, curr_count + 1):
            mid = execute_query("""
                INSERT INTO playoff_brackets
                    (league_id, config_id, bracket_side, round_number, matchup_position, is_bye)
                VALUES (:lid, :cid, :side, :r, :pos, FALSE)
                RETURNING matchup_id
            """, {
                "lid": league_id, "cid": config_id, "side": bracket_side,
                "r": r, "pos": pos,
            }, returning=True)
            matchup_ids[(r, pos)] = mid
        prev_count = curr_count

    # --- Wire next_matchup_id (Round r pos p → Round r+1 pos ceil(p/2)) ---
    for r in range(1, total_rounds):
        positions_in_r = sorted(p for (rr, p) in matchup_ids if rr == r)
        for p in positions_in_r:
            next_pos = math.ceil(p / 2)
            feeds = "home" if p % 2 == 1 else "away"
            next_mid = matchup_ids.get((r + 1, next_pos))
            if next_mid:
                execute_query("""
                    UPDATE playoff_brackets
                    SET next_matchup_id = :nid, feeds_as = :fa
                    WHERE matchup_id = :mid
                """, {"nid": next_mid, "fa": feeds, "mid": matchup_ids[(r, p)]})

    # --- Resolve byes ---
    _resolve_byes(config_id, seeded_teams, num_byes, matchup_ids, league_id)


def _resolve_byes(config_id, seeded_teams, num_byes, matchup_ids, league_id):
    """Set winner_team_id for bye seeds and seed them into their R2 slots."""
    if num_byes == 0:
        return

    r2_positions = sorted(p for (r, p) in matchup_ids if r == 2)
    r1_positions = sorted(p for (r, p) in matchup_ids if r == 1)

    # Find which R2 positions receive a team from R1 (via ceil(p/2) wiring)
    r1_targets = set(math.ceil(p / 2) for p in r1_positions)

    # Unfilled R2 positions get bye seeds (those not targeted by R1)
    unfilled_r2 = [p for p in r2_positions if p not in r1_targets]

    bye_seeds = seeded_teams[:num_byes]
    for bye_seed, bye_pos in zip(bye_seeds, unfilled_r2):
        mid = matchup_ids.get((2, bye_pos))
        if not mid:
            continue
        execute_query("""
            UPDATE playoff_brackets
            SET home_team_id = :tid, home_seed = :seed,
                winner_team_id = :tid, is_bye = TRUE
            WHERE matchup_id = :mid
        """, {
            "tid": bye_seed["team_id"],
            "seed": bye_seed["seed"],
            "mid": mid,
        })


# ---------------------------------------------------------------------------
# Bracket generation — custom
# ---------------------------------------------------------------------------

def generate_custom_bracket(config_id, league_id):
    config = get_playoff_config(league_id)
    if not config:
        st.error("Playoff config not found.")
        return

    num_teams = config["num_teams_in"]
    seeded_teams = get_seeded_teams(league_id, num_teams)
    seed_options = [f"Seed {t['seed']} – {t['team_name']}" for t in seeded_teams]
    seed_map = {f"Seed {t['seed']} – {t['team_name']}": t for t in seeded_teams}

    total_rounds = max(1, math.ceil(math.log2(num_teams)))

    st.markdown("#### Custom Matchup Entry")
    st.info("Enter each matchup for Round 1. Later rounds will be created automatically after scores are submitted.")

    r1_games = num_teams // 2
    matchup_inputs = []
    for i in range(r1_games):
        cols = st.columns(2)
        home_sel = cols[0].selectbox(f"Game {i+1} – Home", seed_options, key=f"custom_h_{config_id}_{i}")
        away_sel = cols[1].selectbox(f"Game {i+1} – Away", seed_options, key=f"custom_a_{config_id}_{i}")
        matchup_inputs.append((home_sel, away_sel))

    if st.button("✅ Submit Custom Bracket", key=f"custom_submit_{config_id}"):
        matchup_ids = {}
        for i, (home_sel, away_sel) in enumerate(matchup_inputs):
            home = seed_map[home_sel]
            away = seed_map[away_sel]
            pos = i + 1
            mid = execute_query("""
                INSERT INTO playoff_brackets
                    (league_id, config_id, bracket_side, round_number, matchup_position,
                     home_seed, away_seed, home_team_id, away_team_id, is_bye)
                VALUES (:lid, :cid, 'main', 1, :pos, :hs, :as_, :htid, :atid, FALSE)
                RETURNING matchup_id
            """, {
                "lid": league_id, "cid": config_id, "pos": pos,
                "hs": home["seed"], "as_": away["seed"],
                "htid": home["team_id"], "atid": away["team_id"],
            }, returning=True)
            matchup_ids[(1, pos)] = mid

        # Pre-create subsequent rounds and wire
        prev_count = r1_games
        for r in range(2, total_rounds + 1):
            curr_count = math.ceil(prev_count / 2)
            for pos in range(1, curr_count + 1):
                mid = execute_query("""
                    INSERT INTO playoff_brackets
                        (league_id, config_id, bracket_side, round_number, matchup_position, is_bye)
                    VALUES (:lid, :cid, 'main', :r, :pos, FALSE)
                    RETURNING matchup_id
                """, {"lid": league_id, "cid": config_id, "r": r, "pos": pos}, returning=True)
                matchup_ids[(r, pos)] = mid
            prev_count = curr_count

        for r in range(1, total_rounds):
            positions_in_r = sorted(p for (rr, p) in matchup_ids if rr == r)
            for p in positions_in_r:
                next_pos = math.ceil(p / 2)
                feeds = "home" if p % 2 == 1 else "away"
                next_mid = matchup_ids.get((r + 1, next_pos))
                if next_mid:
                    execute_query("""
                        UPDATE playoff_brackets
                        SET next_matchup_id = :nid, feeds_as = :fa
                        WHERE matchup_id = :mid
                    """, {"nid": next_mid, "fa": feeds, "mid": matchup_ids[(r, p)]})

        st.success("✅ Custom bracket created!")
        st.experimental_rerun()


# ---------------------------------------------------------------------------
# Bracket generation — split
# ---------------------------------------------------------------------------

def generate_split_bracket(config_id, league_id, seeded_teams, num_byes):
    n = len(seeded_teams)
    half = n // 2

    upper_teams = seeded_teams[:half]
    lower_teams = seeded_teams[half:]

    upper_byes = num_byes // 2
    lower_byes = num_byes - upper_byes

    _generate_side_bracket(config_id, league_id, upper_teams, upper_byes, "upper")
    _generate_side_bracket(config_id, league_id, lower_teams, lower_byes, "lower")


def _generate_side_bracket(config_id, league_id, seeded_teams, num_byes, side):
    """Generate a standard bracket for one side (upper/lower)."""
    generate_standard_bracket(config_id, league_id, seeded_teams, num_byes,
                               bracket_side=side)


# ---------------------------------------------------------------------------
# Game scheduling
# ---------------------------------------------------------------------------

def schedule_playoff_games(config, league_id, matchup_ids=None):
    """Create games rows for ready matchups and link game_id back to bracket."""
    cid = config["config_id"]

    if matchup_ids:
        placeholders = ", ".join(f":mid_{i}" for i in range(len(matchup_ids)))
        params = {f"mid_{i}": m for i, m in enumerate(matchup_ids)}
        params["cid"] = cid
        matchups = execute_query(f"""
            SELECT matchup_id, round_number, home_team_id, away_team_id
            FROM playoff_brackets
            WHERE matchup_id IN ({placeholders})
              AND game_id IS NULL
              AND home_team_id IS NOT NULL
              AND away_team_id IS NOT NULL
              AND is_bye = FALSE
        """, params, fetch=True)
    else:
        matchups = execute_query("""
            SELECT matchup_id, round_number, home_team_id, away_team_id
            FROM playoff_brackets
            WHERE config_id = :cid
              AND game_id IS NULL
              AND home_team_id IS NOT NULL
              AND away_team_id IS NOT NULL
              AND is_bye = FALSE
        """, {"cid": cid}, fetch=True)

    if not matchups:
        return

    playoff_date = config["playoff_date"]
    rink_id = config.get("playoff_rink_id")
    start_time = config.get("start_time") or "6:00 PM"
    slot_minutes = config.get("slot_minutes") or 60
    is_doubleheader = config["is_doubleheader"]

    times_pool = (
        json.loads(config["available_times"])
        if config.get("randomize_time") and config.get("available_times")
        else None
    )
    rinks_pool = (
        json.loads(config["available_rink_ids"])
        if config.get("randomize_rink") and config.get("available_rink_ids")
        else None
    )

    # Derive slot counter from existing playoff games to avoid session-state reset bugs
    existing_row = execute_query("""
        SELECT COUNT(*) FROM games g
        JOIN playoff_brackets pb ON pb.game_id = g.game_id
        WHERE pb.config_id = :cid AND g.is_playoff = TRUE
    """, {"cid": cid}, fetch=True)
    slot_counter = existing_row[0][0] if existing_row else 0

    # Get a new batch id once
    batch_row = execute_query(
        "SELECT COALESCE(MAX(schedule_batch_id), 0) + 1 FROM games", fetch=True
    )
    new_batch = batch_row[0][0] if batch_row else 1

    for matchup_id, round_number, home_team_id, away_team_id in matchups:
        if is_doubleheader:
            game_date = playoff_date
            game_time = (
                random.choice(times_pool) if times_pool
                else _compute_time_slot(start_time, slot_counter, slot_minutes)
            )
            slot_counter += 1
        else:
            game_date = playoff_date + timedelta(days=7 * (round_number - 1))
            game_time = random.choice(times_pool) if times_pool else start_time

        game_rink = random.choice(rinks_pool) if rinks_pool else rink_id

        game_id = execute_query("""
            INSERT INTO games
                (league_id, home_team_id, away_team_id, game_date, game_time,
                 status, rink_id, is_playoff, playoff_matchup_id, schedule_batch_id)
            VALUES
                (:lid, :htid, :atid, :gdate, :gtime,
                 'Scheduled', :rink, TRUE, :mid, :batch)
            RETURNING game_id
        """, {
            "lid": league_id, "htid": home_team_id, "atid": away_team_id,
            "gdate": game_date, "gtime": game_time, "rink": game_rink,
            "mid": matchup_id, "batch": new_batch,
        }, returning=True)

        execute_query("""
            UPDATE playoff_brackets SET game_id = :gid WHERE matchup_id = :mid
        """, {"gid": game_id, "mid": matchup_id})


# ---------------------------------------------------------------------------
# Auto-advance
# ---------------------------------------------------------------------------

def auto_advance_winner(matchup_id):
    """Determine winner, update bracket, seed next slot, schedule next game if ready."""
    rows = execute_query("""
        SELECT pb.matchup_id, pb.game_id, pb.next_matchup_id, pb.feeds_as,
               pb.winner_team_id, pb.config_id, pb.league_id,
               g.home_score, g.away_score, g.home_team_id, g.away_team_id
        FROM playoff_brackets pb
        LEFT JOIN games g ON g.game_id = pb.game_id
        WHERE pb.matchup_id = :mid
    """, {"mid": matchup_id}, fetch=True)

    if not rows:
        return

    row = rows[0]
    (_, game_id, next_mid, feeds_as, existing_winner,
     config_id, league_id,
     home_score, away_score, game_home_team, game_away_team) = row

    # Determine winner from scores
    if home_score is None or away_score is None:
        return
    if home_score > away_score:
        winner = game_home_team
    elif away_score > home_score:
        winner = game_away_team
    else:
        return  # tie — cannot auto-advance

    # Update this matchup's winner
    execute_query("""
        UPDATE playoff_brackets SET winner_team_id = :w WHERE matchup_id = :mid
    """, {"w": winner, "mid": matchup_id})

    if next_mid is None:
        # This team is champion — archive the league
        execute_query("""
            UPDATE leagues SET archived = TRUE, champion_team_id = :cid
            WHERE league_id = :lid
        """, {"cid": winner, "lid": league_id})
        return

    # Seed winner into next matchup
    if feeds_as == "home":
        execute_query("""
            UPDATE playoff_brackets SET home_team_id = :w WHERE matchup_id = :nid
        """, {"w": winner, "nid": next_mid})
    else:
        execute_query("""
            UPDATE playoff_brackets SET away_team_id = :w WHERE matchup_id = :nid
        """, {"w": winner, "nid": next_mid})

    # Check if next matchup now has both teams
    next_row = execute_query("""
        SELECT home_team_id, away_team_id FROM playoff_brackets WHERE matchup_id = :nid
    """, {"nid": next_mid}, fetch=True)

    if next_row and next_row[0][0] and next_row[0][1]:
        config = get_playoff_config(league_id)
        if config:
            schedule_playoff_games(config, league_id, [next_mid])


# ---------------------------------------------------------------------------
# UI — Form renderers
# ---------------------------------------------------------------------------

def render_bracket_config_form(league_id, key_suffix=""):
    """Render bracket fields. Returns dict of current values."""
    ks = f"_{league_id}_{key_suffix}" if key_suffix else f"_{league_id}"
    bracket_format = st.selectbox(
        "Bracket Format",
        ["standard", "custom", "split"],
        key=f"bracket_format{ks}",
    )
    num_teams_in = st.number_input(
        "Number of Teams in Playoffs", min_value=2, step=1, value=4,
        key=f"num_teams{ks}",
    )
    num_byes = st.number_input(
        "Number of Byes (Top Seeds)", min_value=0, step=1, value=0,
        key=f"num_byes{ks}",
    )
    is_doubleheader = st.checkbox(
        "Doubleheader (All games one night)", key=f"dh{ks}"
    )
    return {
        "bracket_format": bracket_format,
        "num_teams_in": num_teams_in,
        "num_byes": num_byes,
        "is_doubleheader": is_doubleheader,
    }


def render_schedule_config_form(league_id, key_suffix=""):
    """Render schedule/logistics fields. Returns dict of current values."""
    ks = f"_{league_id}_{key_suffix}" if key_suffix else f"_{league_id}"

    last_game = execute_query("""
        SELECT MAX(game_date) FROM games
        WHERE league_id = :lid AND is_playoff = FALSE
    """, {"lid": league_id}, fetch=True)
    last_date = last_game[0][0] if last_game and last_game[0][0] else date.today()
    suggested_date = last_date + timedelta(days=7)
    playoff_date = st.date_input("Playoff Start Date", value=suggested_date, key=f"pdate{ks}")

    rink_data = execute_query(
        "SELECT rink_id, rink_name, rink_location FROM rinks", fetch=True
    )
    rink_options = {f"{name} – {loc}": rid for rid, name, loc in rink_data} if rink_data else {}

    # Rink section
    randomize_rink = st.checkbox("Randomize Rink", key=f"rand_rink{ks}")
    if randomize_rink:
        selected_rink_labels = st.multiselect(
            "Available Rinks (pool)", list(rink_options.keys()), key=f"playoff_rinks_multi{ks}"
        )
        available_rink_ids = [rink_options[l] for l in selected_rink_labels if l in rink_options]
        playoff_rink_id = available_rink_ids[0] if available_rink_ids else None
        available_rink_ids_json = json.dumps(available_rink_ids) if available_rink_ids else None
    else:
        selected_rink_label = st.selectbox(
            "Playoff Rink", list(rink_options.keys()), key=f"playoff_rink{ks}"
        )
        playoff_rink_id = rink_options.get(selected_rink_label) if rink_options else None
        available_rink_ids_json = None

    # Time section
    randomize_time = st.checkbox("Randomize Time", key=f"rand_time{ks}")
    time_list_key = f"avail_times{ks}"
    if randomize_time:
        if time_list_key not in st.session_state:
            st.session_state[time_list_key] = []

        col1, col2 = st.columns([3, 1])
        new_time = col1.text_input("Add Time (e.g., 6:00 PM)", key=f"new_time_input{ks}")
        if col2.button("➕ Add", key=f"add_time{ks}"):
            if new_time and new_time not in st.session_state[time_list_key]:
                st.session_state[time_list_key].append(new_time)
                st.experimental_rerun()

        if st.session_state[time_list_key]:
            st.markdown("**Time Pool:**")
            for i, t in enumerate(st.session_state[time_list_key]):
                tc1, tc2 = st.columns([5, 1])
                tc1.markdown(f"- {t}")
                if tc2.button("❌", key=f"rm_time_{i}{ks}"):
                    st.session_state[time_list_key].pop(i)
                    st.experimental_rerun()

        available_times = st.session_state.get(time_list_key, [])
        start_time = None
        available_times_json = json.dumps(available_times) if available_times else None
    else:
        start_time = st.text_input("Start Time (e.g., 6:00 PM)", key=f"start_time{ks}")
        available_times_json = None

    slot_minutes = st.number_input(
        "Minutes per Slot", min_value=15, step=15, value=60,
        key=f"slot_min{ks}",
    )

    return {
        "playoff_date": playoff_date,
        "playoff_rink_id": playoff_rink_id,
        "start_time": start_time,
        "slot_minutes": slot_minutes,
        "randomize_time": randomize_time,
        "randomize_rink": randomize_rink,
        "available_times_json": available_times_json,
        "available_rink_ids_json": available_rink_ids_json,
    }


# ---------------------------------------------------------------------------
# UI — Config expander content
# ---------------------------------------------------------------------------

def render_playoff_config_expander(league_id):
    """Render playoff config form split into bracket and schedule sections."""
    existing = get_playoff_config(league_id)

    # Check if bracket already generated
    bracket_generated = False
    if existing:
        bracket_check = execute_query("""
            SELECT COUNT(*) FROM playoff_brackets WHERE config_id = :cid
        """, {"cid": existing["config_id"]}, fetch=True)
        bracket_generated = bool(bracket_check and bracket_check[0][0] > 0)

    # --- Section A: Bracket Setup ---
    st.markdown("### A — Bracket Setup")

    if bracket_generated:
        st.info("🔒 Bracket already generated. Bracket settings are locked.")
        st.json({
            "format": existing["bracket_format"],
            "teams": existing["num_teams_in"],
            "byes": existing["num_byes"],
            "doubleheader": existing["is_doubleheader"],
        })
    else:
        form_vals = render_bracket_config_form(league_id)
        if st.button("💾 Save Bracket Config", key=f"save_bracket_{league_id}"):
            try:
                save_bracket_config(
                    league_id,
                    form_vals["bracket_format"],
                    form_vals["num_teams_in"],
                    form_vals["num_byes"],
                    form_vals["is_doubleheader"],
                )
                st.success("✅ Bracket configuration saved!")
            except Exception as e:
                st.error(f"Error saving bracket config: {e}")

    st.markdown("---")

    # --- Section B: Schedule Details ---
    st.markdown("### B — Schedule Details")
    sched_vals = render_schedule_config_form(league_id)
    if st.button("💾 Update Schedule Details", key=f"save_sched_{league_id}"):
        try:
            save_schedule_config(
                league_id,
                sched_vals["playoff_date"],
                sched_vals["playoff_rink_id"],
                sched_vals["start_time"],
                sched_vals["slot_minutes"],
                sched_vals["randomize_time"],
                sched_vals["randomize_rink"],
                sched_vals["available_times_json"],
                sched_vals["available_rink_ids_json"],
            )
            st.success("✅ Schedule details updated!")
        except Exception as e:
            st.error(f"Error saving schedule details: {e}")


# ---------------------------------------------------------------------------
# UI — Bracket generator
# ---------------------------------------------------------------------------

def render_playoff_bracket_generator(league_id):
    """Seeds preview + Generate Bracket button in the Build Schedule tab."""
    config = get_playoff_config(league_id)
    if not config:
        st.info("No playoff config found for this league. Complete Step 7 first.")
        return

    seeded_teams = get_seeded_teams(league_id, config["num_teams_in"])

    if seeded_teams:
        st.markdown("#### 🌱 Playoff Seedings")
        for t in seeded_teams:
            st.markdown(
                f"**#{t['seed']}** {t['team_name']} — {t['points']} pts, "
                f"GD: {t['goal_diff']}"
            )

    # Check if bracket already generated
    existing = execute_query("""
        SELECT COUNT(*) FROM playoff_brackets WHERE config_id = :cid
    """, {"cid": config["config_id"]}, fetch=True)

    if existing and existing[0][0] > 0:
        st.success(f"Bracket already generated ({existing[0][0]} matchup rows).")
        return

    fmt = config["bracket_format"]

    if fmt == "custom":
        generate_custom_bracket(config["config_id"], league_id)
        return

    if st.button("🏆 Generate Bracket", key=f"gen_bracket_{league_id}"):
        try:
            if fmt == "standard":
                generate_standard_bracket(
                    config["config_id"], league_id, seeded_teams, config["num_byes"]
                )
                # Schedule Round 1 games immediately
                schedule_playoff_games(config, league_id)
            elif fmt == "split":
                generate_split_bracket(
                    config["config_id"], league_id, seeded_teams, config["num_byes"]
                )
                schedule_playoff_games(config, league_id)
            st.success("✅ Bracket generated and Round 1 games scheduled!")
            st.experimental_rerun()
        except Exception as e:
            st.error(f"Error generating bracket: {e}")


# ---------------------------------------------------------------------------
# UI — Bracket visual display
# ---------------------------------------------------------------------------

def render_bracket_display(league_id, team_map):
    config = get_playoff_config(league_id)
    if not config:
        return

    matchups = execute_query("""
        SELECT matchup_id, bracket_side, round_number, matchup_position,
               home_team_id, away_team_id, is_bye, game_id, winner_team_id,
               home_seed, away_seed
        FROM playoff_brackets
        WHERE config_id = :cid
        ORDER BY bracket_side, round_number, matchup_position
    """, {"cid": config["config_id"]}, fetch=True)

    if not matchups:
        return

    # Group by bracket side
    sides = defaultdict(list)
    for m in matchups:
        sides[m[1]].append(m)

    first_side = True
    for side, side_matchups in sides.items():
        if not first_side:
            st.markdown("---")
        first_side = False

        if side == "upper":
            st.markdown("### ⬆️ Upper Bracket")
        elif side == "lower":
            st.markdown("### ⬇️ Lower Bracket")

        rounds = sorted(set(m[2] for m in side_matchups))
        cols = st.columns(len(rounds))

        for col, rnd in zip(cols, rounds):
            with col:
                st.markdown(f"**Round {rnd}**")
                round_matchups = [m for m in side_matchups if m[2] == rnd]
                for m in round_matchups:
                    mid, bside, rnum, pos, htid, atid, is_bye, gid, winner_tid, hseed, aseed = m

                    home_name = team_map.get(htid, f"Seed {hseed}" if hseed else "TBD")
                    away_name = team_map.get(atid, f"Seed {aseed}" if aseed else "TBD")

                    if is_bye and htid:
                        st.markdown(f"🔄 **{home_name}** *(Bye)*")
                    else:
                        score_line = ""
                        if gid:
                            scores = execute_query(
                                "SELECT home_score, away_score FROM games WHERE game_id = :gid",
                                {"gid": gid}, fetch=True,
                            )
                            if scores and scores[0][0] is not None:
                                score_line = f" — **{scores[0][0]}–{scores[0][1]}**"

                        winner_line = ""
                        if winner_tid:
                            winner_name = team_map.get(winner_tid, "Unknown")
                            winner_line = f" ✅ *{winner_name} wins*"
                            if m[2] == max(rounds) and not m[7]:
                                winner_line = f" 🏆 **CHAMPION: {winner_name}**"

                        st.markdown(
                            f"📋 {home_name} vs {away_name}{score_line}{winner_line}"
                        )


# ---------------------------------------------------------------------------
# UI — Playoff score entry
# ---------------------------------------------------------------------------

def render_playoff_score_entry(league_id, team_map):
    games = execute_query("""
        SELECT g.game_id, g.game_date, g.game_time, g.home_team_id, g.away_team_id,
               g.status, g.home_score, g.away_score, g.playoff_matchup_id
        FROM games g
        WHERE g.league_id = :lid AND g.is_playoff = TRUE
        ORDER BY g.game_date, g.game_time
    """, {"lid": league_id}, fetch=True)

    if not games:
        st.info("No playoff games scheduled yet.")
        return

    st.markdown("### 🏒 Playoff Score Entry")
    for g in games:
        game_id, gdate, gtime, htid, atid, status, hscore, ascore, matchup_id = g
        home = team_map.get(htid, "Unknown")
        away = team_map.get(atid, "Unknown")
        score = (
            f"{hscore if hscore is not None else '–'} – "
            f"{ascore if ascore is not None else '–'}"
        )
        status_icon = "✅" if status == "Completed" else "🟡"

        cols = st.columns([2, 3, 2, 1, 2])
        cols[0].markdown(f"**{gdate}**")
        cols[1].markdown(f"{home} vs {away}")
        cols[2].markdown(score)
        cols[3].markdown(status_icon)

        if cols[4].button("➕ Score", key=f"playoff_score_{game_id}"):
            st.session_state["view_game"] = game_id
            st.session_state["is_playoff_game"] = matchup_id
            st.session_state["active_tab"] = "📅 View All Schedule"
            st.experimental_rerun()


# ---------------------------------------------------------------------------
# UI — Entry point called from View Schedule tab
# ---------------------------------------------------------------------------

def render_playoff_section(league_id, team_map, rink_lookup):
    config = get_playoff_config(league_id)
    if not config:
        return

    existing = execute_query("""
        SELECT COUNT(*) FROM playoff_brackets WHERE config_id = :cid
    """, {"cid": config["config_id"]}, fetch=True)

    if not existing or existing[0][0] == 0:
        st.info("Playoff bracket not yet generated. Use the Build Schedule tab.")
        return

    render_bracket_display(league_id, team_map)
    st.markdown("---")
    render_playoff_score_entry(league_id, team_map)
