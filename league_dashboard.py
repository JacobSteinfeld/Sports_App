from datetime import timedelta
from itertools import combinations
from collections import defaultdict
import random
import pandas as pd
import streamlit as st
from database import execute_query
import numpy as np
import uuid
import playoff_dashboard

def update_standings_for_game(game_id, home_team_id, away_team_id, home_score, away_score, status):
    is_ot = (status == "OT Win")

    if home_score > away_score:
        if is_ot:
            home_win, home_loss, home_draw, home_ot = 1, 0, 0, 0   # OT winner
            away_win, away_loss, away_draw, away_ot = 0, 0, 0, 1   # OT loser
        else:
            home_win, home_loss, home_draw, home_ot = 1, 0, 0, 0
            away_win, away_loss, away_draw, away_ot = 0, 1, 0, 0
    elif home_score < away_score:
        if is_ot:
            home_win, home_loss, home_draw, home_ot = 0, 0, 0, 1   # OT loser
            away_win, away_loss, away_draw, away_ot = 1, 0, 0, 0   # OT winner
        else:
            home_win, home_loss, home_draw, home_ot = 0, 1, 0, 0
            away_win, away_loss, away_draw, away_ot = 1, 0, 0, 0
    else:
        home_win, home_loss, home_draw, home_ot = 0, 0, 1, 0
        away_win, away_loss, away_draw, away_ot = 0, 0, 1, 0

    # Update home team — omit generated columns (points, goal_diff)
    execute_query("""
        INSERT INTO standings (team_id, games_played, wins, losses, draws, overtime_draws,
                               goals_for, goals_against)
        VALUES (:team_id, 1, :win, :loss, :draw, :ot, :gf, :ga)
        ON CONFLICT (team_id) DO UPDATE SET
            games_played = standings.games_played + 1,
            wins = standings.wins + EXCLUDED.wins,
            losses = standings.losses + EXCLUDED.losses,
            draws = standings.draws + EXCLUDED.draws,
            overtime_draws = standings.overtime_draws + EXCLUDED.overtime_draws,
            goals_for = standings.goals_for + EXCLUDED.goals_for,
            goals_against = standings.goals_against + EXCLUDED.goals_against
    """, {
        "team_id": home_team_id,
        "win": home_win, "loss": home_loss, "draw": home_draw, "ot": home_ot,
        "gf": home_score, "ga": away_score
    })

    # Update away team — omit generated columns (points, goal_diff)
    execute_query("""
        INSERT INTO standings (team_id, games_played, wins, losses, draws, overtime_draws,
                               goals_for, goals_against)
        VALUES (:team_id, 1, :win, :loss, :draw, :ot, :gf, :ga)
        ON CONFLICT (team_id) DO UPDATE SET
            games_played = standings.games_played + 1,
            wins = standings.wins + EXCLUDED.wins,
            losses = standings.losses + EXCLUDED.losses,
            draws = standings.draws + EXCLUDED.draws,
            overtime_draws = standings.overtime_draws + EXCLUDED.overtime_draws,
            goals_for = standings.goals_for + EXCLUDED.goals_for,
            goals_against = standings.goals_against + EXCLUDED.goals_against
    """, {
        "team_id": away_team_id,
        "win": away_win, "loss": away_loss, "draw": away_draw, "ot": away_ot,
        "gf": away_score, "ga": home_score
    })



def show_game_stats_editor(game_id, team_map, rink_lookup):
    # Fetch game details
    game = execute_query("""
        SELECT game_id, game_date, game_time, home_team_id, away_team_id, rink_id, status, home_score, away_score
        FROM games
        WHERE game_id = :game_id
    """, {"game_id": game_id}, fetch=True)[0]

    home_id, away_id = game[3], game[4]
    home_name = team_map.get(home_id, "Unknown")
    away_name = team_map.get(away_id, "Unknown")
    rink = rink_lookup.get(game[5], "Unknown")

    st.subheader(f"📋 {home_name} vs {away_name} @ {rink}")

    # === Team Scores ===
    col1, col2 = st.columns(2)
    with col1:
        home_score = st.number_input(f"{home_name} Score", value=game[7] or 0, min_value=0, key=f"home_score_{game_id}")
    with col2:
        away_score = st.number_input(f"{away_name} Score", value=game[8] or 0, min_value=0, key=f"away_score_{game_id}")

    # Load any already-saved stats for this game so inputs pre-fill correctly
    saved_stats = execute_query(
        "SELECT player_id, goals, assists, saves, goals_allowed FROM player_stats WHERE game_id = :game_id",
        {"game_id": game_id}, fetch=True
    )
    saved = {row[0]: row[1:] for row in saved_stats} if saved_stats else {}

    # === Player Stats Entry ===
    def render_team_stats(team_id, team_label):
        st.markdown(f"### 🏒 {team_label} Player Stats")
        players = execute_query("""
            SELECT pt.player_id, pt.first_name, pt.last_name,
                   COALESCE(pt.email, p.email) as email, pt.position
            FROM player_teams pt
            LEFT JOIN players p ON p.player_id = pt.player_id
            WHERE pt.team_id = :team_id
        """, {"team_id": team_id}, fetch=True)

        stat_inputs = []
        for i, (pid, fname, lname, email, position) in enumerate(players):
            player_name = f"{fname} {lname}".strip() if fname and lname else email or "Unknown Player"
            is_goalie = (position or "").lower() == "goalie"

            # Use player_id for registered players, email (or index) for unregistered
            key_id = pid if pid is not None else (email or f"anon_{i}")
            existing = saved.get(pid, (0, 0, 0, 0))
            col1, col2 = st.columns(2)
            goals = col1.number_input(f"{player_name} Goals", min_value=0, value=int(existing[0]), key=f"goals_{game_id}_{key_id}")
            assists = col2.number_input(f"{player_name} Assists", min_value=0, value=int(existing[1]), key=f"assists_{game_id}_{key_id}")

            saves = goals_allowed = 0
            if is_goalie:
                col3, col4 = st.columns(2)
                saves = col3.number_input(f"{player_name} Saves", min_value=0, value=int(existing[2]), key=f"saves_{game_id}_{key_id}")
                goals_allowed = col4.number_input(f"{player_name} Goals Allowed", min_value=0, value=int(existing[3]), key=f"ga_{game_id}_{key_id}")

            stat_inputs.append((pid, email, goals, assists, saves, goals_allowed))
        return stat_inputs

    home_stats = render_team_stats(home_id, home_name)
    away_stats = render_team_stats(away_id, away_name)

    if st.button("💾 Submit All Stats"):
        already_completed = (game[6] == "Completed")
        status = "Completed"

        # ✅ Update game status and score
        execute_query("""
            UPDATE games
            SET home_score = :home_score, away_score = :away_score, status = :status
            WHERE game_id = :game_id
        """, {
            "home_score": home_score,
            "away_score": away_score,
            "status": status,
            "game_id": game_id
        })

        # ✅ Update standings only on first completion to avoid double-counting
        if not already_completed:
            update_standings_for_game(game_id, home_id, away_id, home_score, away_score, status)

        # ✅ Save player stats
        for pid, email, goals, assists, saves, goals_allowed in home_stats + away_stats:
            if not pid:
                continue  # Skip players without valid ID (likely inactive)

            points = goals + assists
            execute_query("""
                INSERT INTO player_stats (
                    game_id, player_id, player_email, goals, assists, saves, goals_allowed, points
                )
                VALUES (
                    :game_id, :player_id, :player_email, :goals, :assists, :saves, :goals_allowed, :points
                )
                ON CONFLICT (game_id, player_email) DO UPDATE
                SET goals = EXCLUDED.goals,
                    assists = EXCLUDED.assists,
                    saves = EXCLUDED.saves,
                    goals_allowed = EXCLUDED.goals_allowed,
                    points = EXCLUDED.points
            """, {
                "game_id": game_id,
                "player_id": pid,
                "player_email": email,
                "goals": goals,
                "assists": assists,
                "saves": saves or 0,
                "goals_allowed": goals_allowed or 0,
                "points": points
        
            })




        st.success("✅ All stats saved for both active and inactive players!")
        if st.session_state.get("is_playoff_game"):
            playoff_dashboard.auto_advance_winner(st.session_state["is_playoff_game"])
            st.session_state["is_playoff_game"] = None
        st.session_state["view_game"] = None
        st.experimental_rerun()

    if st.button("🔙 Back to Schedule"):
        st.session_state["view_game"] = None
        st.session_state["active_tab"] = "📅 View All Schedule"
        st.experimental_rerun()




def render_schedule_with_buttons(games, team_map, rink_lookup):
    st.markdown("### 📋 League Schedule with Scores + Stat Entry Buttons")
    for g in games:
        home = team_map.get(g[3], "Unknown")
        away = team_map.get(g[4], "Unknown")
        rink = rink_lookup.get(g[5], "Unknown")
        score_display = f"{g[7] if g[7] is not None else '-'} - {g[8] if g[8] is not None else '-'}"

        cols = st.columns([3, 3, 3, 2, 2])
        cols[0].markdown(f"**{g[1]}**")
        cols[1].markdown(f"{home} vs {away}")
        cols[2].markdown(rink)
        cols[3].markdown(score_display)
        if cols[4].button("➕ Add Score/Stats", key=f"score_btn_{g[0]}"):
            st.session_state["view_game"] = g[0]
            st.experimental_rerun()

def get_aligned_start_date(season_start, game_day_name):
    day_name_to_idx = {
        "Monday": 0, "Tuesday": 1, "Wednesday": 2,
        "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6
    }
    selected_day_idx = day_name_to_idx[game_day_name]
    current_day_idx = season_start.weekday()

    if current_day_idx == selected_day_idx:
        return season_start  # ✅ DO NOT SHIFT!
    elif current_day_idx < selected_day_idx:
        delta_days = selected_day_idx - current_day_idx
    else:
        delta_days = 7 - (current_day_idx - selected_day_idx)

    return season_start + timedelta(days=delta_days)

def view_schedule_with_scores(league_id, team_map, rink_lookup):
    st.markdown("### 📊 League Schedule & Score Input")

    games = execute_query("""
        SELECT game_id, game_date, game_time, home_team_id, away_team_id,
               rink_id, status, home_score, away_score
        FROM games
        WHERE league_id = :league_id
        ORDER BY game_date, game_time
    """, {"league_id": league_id}, fetch=True)

    if not games:
        st.info("No scheduled games found for this league.")
        return

    for i, game in enumerate(games):
        home_team = team_map.get(game[3], "Unknown")
        away_team = team_map.get(game[4], "Unknown")
        rink = rink_lookup.get(game[5], "Unknown")

        st.markdown("---")
        st.write(f"**{game[1]} | {home_team} vs {away_team} @ {rink}**")

        col1, col2 = st.columns(2)
        with col1:
            home_score = st.number_input(f"{home_team} Score", key=f"home_score_{i}", value=game[7] if game[7] is not None else 0, min_value=0)
        with col2:
            away_score = st.number_input(f"{away_team} Score", key=f"away_score_{i}", value=game[8] if game[8] is not None else 0, min_value=0)

        if st.button("Update Score", key=f"update_button_{i}"):
            execute_query("""
                UPDATE games
                SET home_score = :home_score,
                    away_score = :away_score,
                    status = 'Completed'
                WHERE game_id = :game_id
            """, {
                "home_score": home_score,
                "away_score": away_score,
                "game_id": game[0]
            })
            st.success(f"Updated: {home_team} {home_score} - {away_score} {away_team}")

            
def create_new_season(old_league_id, proposed_start_date):
    """Copy league + teams + rosters into a new season row."""
    try:
        old = execute_query("""
            SELECT league_name, rink_id, season_number FROM leagues WHERE league_id = :lid
        """, {"lid": old_league_id}, fetch=True)
        if not old:
            st.error("Could not find old league.")
            return
        league_name, rink_id, old_season = old[0]
        new_season = old_season + 1

        # Guard: don't create if this season number already exists for this league name
        already_exists = execute_query("""
            SELECT league_id FROM leagues
            WHERE league_name = :name AND season_number = :sn
        """, {"name": league_name, "sn": new_season}, fetch=True)
        if already_exists:
            st.warning(f"Season {new_season} for {league_name} already exists.")
            return

        new_league_id = execute_query("""
            INSERT INTO leagues (league_name, rink_id, season_number)
            VALUES (:name, :rid, :sn)
            RETURNING league_id
        """, {"name": league_name, "rid": rink_id, "sn": new_season}, returning=True)

        old_teams = execute_query("""
            SELECT team_id, team_name, manager_id FROM teams WHERE league_id = :lid
        """, {"lid": old_league_id}, fetch=True)

        for old_team_id, team_name, manager_id in (old_teams or []):
            new_team_id = execute_query("""
                INSERT INTO teams (team_name, league_id, manager_id, manager_accepted,
                                   roster_submitted, roster_review_pending)
                VALUES (:tn, :lid, :mid, TRUE, FALSE, TRUE)
                RETURNING team_id
            """, {"tn": team_name, "lid": new_league_id, "mid": manager_id}, returning=True)

            execute_query("""
                INSERT INTO player_teams
                    (player_id, team_id, jersey_number, first_name, last_name,
                     position, email, team_name)
                SELECT player_id, :new_tid, jersey_number, first_name, last_name,
                       position, email, :tn
                FROM player_teams
                WHERE team_id = :old_tid
            """, {"new_tid": new_team_id, "old_tid": old_team_id, "tn": team_name})

        # Copy playoff config skeleton (no scheduling fields)
        old_cfg = execute_query("""
            SELECT bracket_format, num_teams_in, num_byes, is_doubleheader
            FROM playoff_configs
            WHERE league_id = :lid
            ORDER BY created_at DESC LIMIT 1
        """, {"lid": old_league_id}, fetch=True)
        if old_cfg:
            fmt, nt, nb, dh = old_cfg[0]
            execute_query("""
                INSERT INTO playoff_configs (league_id, bracket_format, num_teams_in, num_byes, is_doubleheader)
                VALUES (:lid, :fmt, :nt, :nb, :dh)
            """, {"lid": new_league_id, "fmt": fmt, "nt": nt, "nb": nb, "dh": dh})

        new_label = f"{league_name} (Season {new_season})"
        st.session_state["season_created_msg"] = f"✅ Season {new_season} created! Select **{new_label}** in the Build Schedule tab to set up games."
        st.session_state["preselect_schedule_league"] = new_label
        st.experimental_rerun()

    except Exception as e:
        st.error(f"❌ Error creating new season: {e}")


def render_restart_season_prompt(league_id):
    """Show season-restart UI when a league is archived (champion determined)."""
    row = execute_query("""
        SELECT l.archived, l.champion_team_id, l.season_number, t.team_name
        FROM leagues l
        LEFT JOIN teams t ON t.team_id = l.champion_team_id
        WHERE l.league_id = :lid
    """, {"lid": league_id}, fetch=True)
    if not row:
        return
    archived, champion_id, season_num, champion_name = row[0]
    if not archived:
        return

    st.markdown("---")
    st.success(f"🏆 Season {season_num} is complete! Champion: **{champion_name or 'TBD'}**")

    last_game = execute_query("""
        SELECT MAX(game_date) FROM games WHERE league_id = :lid
    """, {"lid": league_id}, fetch=True)
    last_date = last_game[0][0] if last_game and last_game[0][0] else None

    import datetime as _dt
    default_start = (last_date + _dt.timedelta(days=7)) if last_date else _dt.date.today()

    new_start = st.date_input(
        f"New Season Start Date", value=default_start,
        key=f"new_season_start_{league_id}"
    )
    if st.button(f"🔄 Start Season {season_num + 1}", key=f"start_season_{league_id}"):
        create_new_season(league_id, new_start)


def render_edit_game_form(game_id):
    """Inline form to edit game date, time, and rink."""
    game = execute_query("""
        SELECT game_date, game_time, rink_id FROM games WHERE game_id = :gid
    """, {"gid": game_id}, fetch=True)
    if not game:
        st.session_state["edit_game_time_id"] = None
        return
    cur_date, cur_time, cur_rink_id = game[0]

    rink_data = execute_query("SELECT rink_id, rink_name, rink_location FROM rinks", fetch=True)
    rink_options = {f"{name} – {loc}": rid for rid, name, loc in rink_data} if rink_data else {}
    rink_reverse = {v: k for k, v in rink_options.items()}

    st.markdown("#### ✏️ Edit Game Details")
    col1, col2, col3 = st.columns(3)
    import datetime as _dt
    default_date = cur_date if isinstance(cur_date, _dt.date) else _dt.date.today()
    new_date = col1.date_input("Date", value=default_date, key=f"edit_date_{game_id}")
    new_time = col2.text_input("Time", value=cur_time or "", key=f"edit_time_{game_id}")
    current_rink_label = rink_reverse.get(cur_rink_id, list(rink_options.keys())[0] if rink_options else "")
    rink_keys = list(rink_options.keys())
    rink_idx = rink_keys.index(current_rink_label) if current_rink_label in rink_keys else 0
    new_rink_label = col3.selectbox("Rink", rink_keys, index=rink_idx, key=f"edit_rink_{game_id}")
    new_rink_id = rink_options.get(new_rink_label, cur_rink_id)

    save_col, cancel_col = st.columns([1, 5])
    if save_col.button("💾 Save Changes", key=f"edit_save_{game_id}"):
        execute_query("""
            UPDATE games SET game_date = :gdate, game_time = :gtime, rink_id = :rid
            WHERE game_id = :gid
        """, {"gdate": new_date, "gtime": new_time, "rid": new_rink_id, "gid": game_id})
        st.session_state["edit_game_time_id"] = None
        st.experimental_rerun()
    if cancel_col.button("✕ Cancel", key=f"edit_cancel_{game_id}"):
        st.session_state["edit_game_time_id"] = None
        st.experimental_rerun()


def render_view_schedule():
    st.subheader("📅 Full League Schedule")

    # Show post-season-creation confirmation if present
    msg = st.session_state.pop("season_created_msg", None)
    if msg:
        st.success(msg)

    # League selection — show season number to distinguish same-name leagues
    leagues = execute_query("""
        SELECT league_id, league_name || ' (Season ' || season_number || ')' AS label
        FROM leagues ORDER BY league_name, season_number
    """, fetch=True)
    league_map = {label: lid for lid, label in leagues}
    league_name = st.selectbox("Select League to View", list(league_map.keys()), key="view_schedule_league")
    league_id = league_map[league_name]

    # Team and rink mappings
    teams = execute_query("SELECT team_id, team_name FROM teams WHERE league_id = :league_id", {"league_id": league_id}, fetch=True)
    team_map = {tid: name for tid, name in teams}

    rink_data = execute_query("SELECT rink_id, rink_name, rink_location FROM rinks", fetch=True)
    rink_lookup = {rid: f"{name} - {loc}" for rid, name, loc in rink_data}

    # Fetch games
    games = execute_query("""
        SELECT game_id, game_date, game_time, home_team_id, away_team_id,
               rink_id, status, home_score, away_score
        FROM games
        WHERE league_id = :league_id
        ORDER BY game_date, game_time
    """, {"league_id": league_id}, fetch=True)

    if not games:
        st.info("No games scheduled yet for this league.")
        # Still show playoff section if bracket exists
        st.markdown("---")
        st.markdown("## 🏆 Playoffs")
        playoff_dashboard.render_playoff_section(league_id, team_map, rink_lookup)
        render_restart_season_prompt(league_id)
        return

    # Display DataFrame of schedule
    st.markdown("### 📋 Saved Schedule (With Scores)")
    display_games = []
    for g in games:
        display_games.append({
            "Date": g[1],
            "Time": g[2],
            "Home": team_map.get(g[3], "Unknown"),
            "Away": team_map.get(g[4], "Unknown"),
            "Rink": rink_lookup.get(g[5], "Unknown"),
            "Home Score": g[7] if g[7] is not None else "",
            "Away Score": g[8] if g[8] is not None else "",
            "Status": "✅ Completed" if g[6] == "Completed" else "🟡 Scheduled"
        })
    df = pd.DataFrame(display_games)
    st.dataframe(df, use_container_width=True)
    csv = df.to_csv(index=False)
    st.download_button("📥 Download Schedule", data=csv, file_name="league_schedule.csv", mime="text/csv")

    # List of games with a button to add scores/stats
    st.markdown("### ✏️ Add Score / Stats")

    # Show inline edit form if active
    if st.session_state.get("edit_game_time_id"):
        render_edit_game_form(st.session_state["edit_game_time_id"])
        st.markdown("---")

    clicked_game_id = None
    for g in games:
        home = team_map.get(g[3], "Unknown")
        away = team_map.get(g[4], "Unknown")
        rink = rink_lookup.get(g[5], "Unknown")
        score_display = f"{g[7] if g[7] is not None else '-'} - {g[8] if g[8] is not None else '-'}"

        cols = st.columns([3, 3, 3, 2, 1, 1])
        cols[0].markdown(f"**{g[1]}**")
        cols[1].markdown(f"{home} vs {away}")
        cols[2].markdown(rink)
        cols[3].markdown(score_display)

        if cols[4].button("➕", key=f"score_btn_{g[0]}", help="Add Score/Stats"):
            clicked_game_id = g[0]
            break

        if cols[5].button("✏️", key=f"edit_btn_{g[0]}", help="Edit Game Time"):
            st.session_state["edit_game_time_id"] = g[0]
            st.experimental_rerun()

    if clicked_game_id is not None:
        st.session_state["view_game"] = clicked_game_id
        st.session_state["active_tab"] = "📅 View All Schedule"
        st.experimental_rerun()

    # === Playoff Section ===
    st.markdown("---")
    st.markdown("## 🏆 Playoffs")
    playoff_dashboard.render_playoff_section(league_id, team_map, rink_lookup)

    # === Season Restart (shown when playoff champion has been determined) ===
    render_restart_season_prompt(league_id)


def schedule_builder():
    st.subheader("📅 Smart League Schedule Builder")

    if "generated_games" not in st.session_state:
        st.session_state.generated_games = []

    scheduled_games = []

    # League selection — include season number so same-name leagues are distinct
    leagues = execute_query("""
        SELECT league_id, league_name || ' (Season ' || season_number || ')' AS label
        FROM leagues ORDER BY league_name, season_number
    """, fetch=True)
    league_map = {label: lid for lid, label in leagues}
    league_labels = list(league_map.keys())

    # Pre-select newly created season if coming from season restart
    preselect = st.session_state.pop("preselect_schedule_league", None)
    default_idx = league_labels.index(preselect) if preselect and preselect in league_labels else 0
    league_label = st.selectbox("Select League", league_labels, index=default_idx, key="sb_league_select")
    league_id = league_map[league_label]

    # Fetch prior season settings to use as defaults (same league_name, previous season)
    prior_settings = execute_query("""
        SELECT g.game_date, g.game_time
        FROM games g
        JOIN leagues l ON g.league_id = l.league_id
        WHERE l.league_name = (
            SELECT league_name FROM leagues WHERE league_id = :lid
        ) AND l.league_id != :lid
        ORDER BY l.season_number DESC, g.game_date ASC
        LIMIT 1
    """, {"lid": league_id}, fetch=True)

    import datetime as _dt
    default_season_start = (
        prior_settings[0][0] if prior_settings and prior_settings[0][0]
        else _dt.date.today()
    )

    # Season setup
    game_day = st.selectbox("Choose Game Day", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
    season_start = st.date_input("Season Start Date", value=default_season_start)
    total_weeks = st.number_input("Season Length (Weeks)", min_value=1, step=1)
    games_per_team = st.number_input("How Many Games per Team?", min_value=1, step=1)

    aligned_start = get_aligned_start_date(season_start, game_day)
    st.info(f"🗓️ First games will begin on **{aligned_start.strftime('%A %m/%d/%Y')}**.")

    # Blackout weeks
    week_labels = [f"Week {i+1} ({(aligned_start + timedelta(weeks=i)).strftime('%b %d')})" for i in range(int(total_weeks))]
    blackout_dict = {label: i for i, label in enumerate(week_labels)}
    selected_blackouts = st.multiselect("Select any blackout weeks", list(blackout_dict.keys()))
    blackout_weeks = [blackout_dict[label] for label in selected_blackouts]

    # Time slots
    st.markdown("### ⏱️ Time Slot Setup")
    if "custom_time_slots" not in st.session_state:
        st.session_state.custom_time_slots = []

    num_slots = st.number_input("How many time slots for this league?", min_value=1, step=1)
    for i in range(num_slots):
        col1, col2, col3 = st.columns([3, 1, 1])
        with col1:
            time_val = st.text_input(f"Enter Time Slot {i+1}", key=f"slot_time_{i}")
        with col2:
            meridiem = st.selectbox("AM/PM", ["AM", "PM"], key=f"slot_meridiem_{i}")
        with col3:
            if st.button("Enter", key=f"slot_enter_{i}"):
                full_time = f"{time_val.strip()} {meridiem}"
                if full_time not in st.session_state.custom_time_slots:
                    st.session_state.custom_time_slots.append(full_time)

    if st.session_state.custom_time_slots:
        st.success("Current Time Slots:")
        for i, slot in enumerate(st.session_state.custom_time_slots):
            col1, col2 = st.columns([5, 1])
            with col1:
                st.markdown(f"- {slot}")
            with col2:
                if st.button("❌ Remove", key=f"remove_slot_{i}"):
                    st.session_state.custom_time_slots.pop(i)
                    st.experimental_rerun()

    if st.button("🧹 Reset All Time Slots"):
        st.session_state.custom_time_slots.clear()
        st.experimental_rerun()

    time_slots = st.session_state.custom_time_slots
    if not time_slots:
        st.warning("⚠️ You must enter at least one valid time slot.")

    # Teams and rinks
    teams = execute_query("SELECT team_id, team_name FROM teams WHERE league_id = :league_id", {"league_id": league_id}, fetch=True)
    team_map = {tid: name for tid, name in teams}
    all_teams = list(team_map.keys())

    rink_data = execute_query("SELECT rink_id, rink_name, rink_location FROM rinks", fetch=True)
    rink_lookup = {f"{name} - {loc}": rid for rid, name, loc in rink_data}
    selected_rinks = st.multiselect("Select Rinks", list(rink_lookup.keys()))

    # Restrictions
    restricted_rinks = {}
    st.markdown("⏰ Optional: Rink Restrictions")
    for rink in selected_rinks:
        restricted = st.multiselect(f"Times NOT allowed at {rink}", time_slots, key=f"rest_{rink}")
        if restricted:
            restricted_rinks[rink] = restricted

    randomize_times = st.checkbox("Randomize Game Times", value=True)
    allow_doubleheaders = st.checkbox("Allow Doubleheaders If Needed", value=False)

    # Generate schedule
    if st.button("🛠️ Generate Schedule"):
        from itertools import combinations
        from collections import defaultdict
        import random

        total_games = (games_per_team * len(all_teams)) // 2
        game_dates = []
        week_idx = 0

        while len(game_dates) < total_games and week_idx < 52:
            if week_idx not in blackout_weeks:
                game_date = aligned_start + timedelta(weeks=week_idx)
                game_dates.append(game_date)
            week_idx += 1

        week_slots = {}
        for week_idx, date in enumerate(game_dates):
            slots = [(rink_lookup[r], t) for r in selected_rinks for t in time_slots if t not in restricted_rinks.get(r, [])]
            if randomize_times:
                random.shuffle(slots)
            week_slots[week_idx] = slots

        base_matchups = list(combinations(all_teams, 2))
        full_matchups = []
        while len(full_matchups) < total_games * 2:
            random.shuffle(base_matchups)
            full_matchups.extend(base_matchups)
        full_matchups = full_matchups[:total_games * 2]

        team_total = {tid: 0 for tid in all_teams}
        home_games = {tid: 0 for tid in all_teams}
        matchup_history = defaultdict(int)
        matchup_last_week = {}
        played_dates = {tid: set() for tid in all_teams}
        weekly_matchups = {w: set() for w in range(len(game_dates))}
        scheduled_games = []
        min_gap = 2

        for week, current_date in enumerate(game_dates):
            slots = week_slots[week]
            if all(g >= games_per_team for g in team_total.values()):
                break

            games_placed_this_week = 0
            full_matchups.sort(key=lambda x: (matchup_history[(min(x[0], x[1]), max(x[0], x[1]))], team_total[x[0]] + team_total[x[1]]))

            while slots:
                placed = False
                for home, away in full_matchups:
                    key = (min(home, away), max(home, away))
                    last_played = matchup_last_week.get(key, -999)
                    if home_games[home] > home_games[away]:
                        home, away = away, home

                    if (
                        team_total[home] < games_per_team and
                        team_total[away] < games_per_team and
                        current_date not in played_dates[home] and
                        current_date not in played_dates[away] and
                        key not in weekly_matchups[week] and
                        matchup_history[key] < 4 and
                        week - last_played >= min_gap
                    ):
                        rink_id, time = slots.pop(0)
                        scheduled_games.append({
                            "league_id": league_id,
                            "home": home,
                            "away": away,
                            "date": current_date,
                            "time": time,
                            "rink_id": rink_id
                        })
                        team_total[home] += 1
                        team_total[away] += 1
                        home_games[home] += 1
                        matchup_history[key] += 1
                        matchup_last_week[key] = week
                        played_dates[home].add(current_date)
                        played_dates[away].add(current_date)
                        weekly_matchups[week].add(key)
                        games_placed_this_week += 1
                        placed = True
                        break
                if not placed:
                    if allow_doubleheaders:
                        # Fallback: allow teams to play twice on the same day
                        for home, away in full_matchups:
                            key = (min(home, away), max(home, away))
                            last_played = matchup_last_week.get(key, -999)
                            if home_games[home] > home_games[away]:
                                home, away = away, home
                            if (
                                team_total[home] < games_per_team and
                                team_total[away] < games_per_team and
                                key not in weekly_matchups[week] and
                                matchup_history[key] < 4 and
                                week - last_played >= min_gap
                            ):
                                rink_id, time = slots.pop(0)
                                scheduled_games.append({
                                    "league_id": league_id,
                                    "home": home,
                                    "away": away,
                                    "date": current_date,
                                    "time": time,
                                    "rink_id": rink_id
                                })
                                team_total[home] += 1
                                team_total[away] += 1
                                home_games[home] += 1
                                matchup_history[key] += 1
                                matchup_last_week[key] = week
                                played_dates[home].add(current_date)
                                played_dates[away].add(current_date)
                                weekly_matchups[week].add(key)
                                placed = True
                                break
                    if not placed:
                        break

        st.session_state.generated_games = scheduled_games
        st.success("✅ Schedule generated!")

    # View final schedule
    if st.session_state.generated_games:
        st.markdown("### 📋 Saved Schedule")
        df = pd.DataFrame(st.session_state.generated_games)
        df["Home"] = df["home"].map(team_map)
        df["Away"] = df["away"].map(team_map)
        df["Facility"] = df["rink_id"].map({v: k for k, v in rink_lookup.items()})
        df = df[["date", "time", "Home", "Away", "Facility"]]
        st.dataframe(df, use_container_width=True)
        csv = df.to_csv(index=False)
        st.download_button("📥 Download Schedule as CSV", data=csv, file_name="league_schedule.csv", mime="text/csv")

    # Submit to database
    with st.form("submit_schedule_form"):
        if st.form_submit_button("✅ Submit Season Schedule"):
            submitted_games = st.session_state.generated_games
            latest_batch = execute_query("SELECT COALESCE(MAX(schedule_batch_id), 0) FROM games", fetch=True)[0][0]
            new_batch = latest_batch + 1
            success_count = 0
            for g in submitted_games:
                try:
                    execute_query("""
                        INSERT INTO games (
                            league_id, home_team_id, away_team_id,
                            game_date, game_time, status, rink_id, schedule_batch_id
                        ) VALUES (
                            :league_id, :home, :away,
                            :date, :time, 'Scheduled', :rink_id, :batch_id
                        )
                    """, {
                        "league_id": g["league_id"],
                        "home": g["home"],
                        "away": g["away"],
                        "date": g["date"],
                        "time": g["time"],
                        "rink_id": g["rink_id"],
                        "batch_id": new_batch
                    })
                    success_count += 1
                except Exception as e:
                    st.error(f"❌ Error: {e}")
            st.success(f"✅ {success_count} games saved in batch {new_batch}!")

    if st.button("🧹 Delete Most Recent Schedule"):
        try:
            latest_batch = execute_query("SELECT MAX(schedule_batch_id) FROM games WHERE league_id = :league_id", {"league_id": league_id}, fetch=True)[0][0]
            if latest_batch:
                execute_query("DELETE FROM games WHERE league_id = :league_id AND schedule_batch_id = :batch_id", {"league_id": league_id, "batch_id": latest_batch})
                st.success(f"✅ Schedule batch {latest_batch} deleted.")
                st.experimental_rerun()
            else:
                st.info("ℹ️ No schedule to delete.")
        except Exception as e:
            st.error(f"❌ Error deleting schedule: {e}")

def main():

    st.title("🏒 League Manager Dashboard")
    st.subheader("Welcome, League Manager!")

    # Handle game view routing
    if "view_game" not in st.session_state:
        st.session_state["view_game"] = None

    st.session_state.setdefault("is_playoff_game", None)
    st.session_state.setdefault("playoff_prompt_league_id", None)
    st.session_state.setdefault("playoff_prompt_stage", None)
    st.session_state.setdefault("edit_game_time_id", None)

    if "view_team_roster" not in st.session_state:
        st.session_state["view_team_roster"] = None

    if "active_tab" not in st.session_state:
        st.session_state["active_tab"] = "Build Schedule"

    if st.session_state["view_game"]:
        try:
            game_id = st.session_state["view_game"]
            league_id = execute_query(
                "SELECT league_id FROM games WHERE game_id = :game_id",
                {"game_id": game_id}, fetch=True
            )[0][0]

            teams = execute_query(
                "SELECT team_id, team_name FROM teams WHERE league_id = :league_id",
                {"league_id": league_id}, fetch=True
            )
            team_map = {tid: name for tid, name in teams}

            rink_data = execute_query("SELECT rink_id, rink_name, rink_location FROM rinks", fetch=True)
            rink_lookup = {rid: f"{name} - {loc}" for rid, name, loc in rink_data}

            show_game_stats_editor(game_id, team_map, rink_lookup)
            st.stop()

        except Exception as e:
            st.error(f"Error loading game stats: {e}")
            st.session_state["view_game"] = None
            st.experimental_rerun()

    

    if st.session_state["view_team_roster"]:
        if st.button("🔙 Back to Dashboard"):
            st.session_state["view_team_roster"] = None
            st.experimental_rerun()
        else:
            show_team_roster(st.session_state["view_team_roster"])
            return

    st.markdown("Use the steps below to set up your league in order.")

    # Step 1: Add Rink
    with st.expander("🏟️ Step 1: Add Rink"):
        rink_name = st.text_input(
            "Facility Name",
            placeholder="e.g., Corona Inline"
        )
        st.markdown(
            "🔹 **This is the name of the overall facility** (e.g., Corona Inline, Irvine Inline). "
            "You only need to enter this once per location."
        )

        rink_location = st.text_input(
            "Rink Surface Name",
            placeholder="e.g., Rink 1"
        )
        st.markdown(
            "🔹 **This refers to the specific playing surface** (e.g., Rink 1). "
            "Submit one at a time using the button below."
        )

        if st.button("Add Rink"):
            if not rink_name or not rink_location:
                st.warning("Both Rink Name and Rink Location are required.")
            else:
                try:
                    execute_query(
                        """
                        INSERT INTO rinks (rink_name, rink_location)
                        VALUES (:rink_name, :rink_location)
                        """,
                        {"rink_name": rink_name, "rink_location": rink_location}
                    )
                    st.success(f"Rink '{rink_name}' - '{rink_location}' added successfully.")
                except Exception as e:
                    st.error(f"Error adding rink: {e}")

    # Step 2: Set Rink Link
    with st.expander("🌐 Step 2: Set Rink Link"):
        rinks = execute_query("SELECT rink_id, rink_name FROM rinks", fetch=True)
        rink_map = {name: rid for rid, name in rinks} if rinks else {}
        selected_rink = st.selectbox("Select Rink to Edit Link", list(rink_map.keys()))
        rink_url = st.text_input("Rink Schedule URL", placeholder="e.g., https://coronainlinehockey.com/schedule", help="Optional: Add a link to the rink’s external schedule page.")
        if st.button("Save Rink Link"):
            try:
                execute_query("UPDATE rinks SET rink_url = :url WHERE rink_name = :rink", {
                    "url": rink_url,
                    "rink": selected_rink
                })
                st.success(f"✅ Link saved for {selected_rink}")
            except Exception as e:
                st.error(f"Error saving rink link: {e}")

    # Step 3: Create League
    with st.expander("🏆 Step 3: Create League"):
        league_name = st.text_input("League Name", placeholder="e.g., Fall 2025 Adult League", help="Name of the specific league you're creating at the selected facility.")
        if st.button("Create League"):
            try:
                new_league_id = execute_query(
                    "INSERT INTO leagues (league_name, rink_id) VALUES (:league_name, :rink_id) RETURNING league_id",
                    {"league_name": league_name, "rink_id": rink_map[selected_rink]},
                    returning=True,
                )
                st.success(f"League '{league_name}' created at '{selected_rink}'")
                st.session_state["playoff_prompt_league_id"] = new_league_id
                st.session_state["playoff_prompt_stage"] = "ask"
            except Exception as e:
                st.error(f"Error creating league: {e}")

        # Inline playoff prompt (driven by session state set after league creation)
        _prompt_lid = st.session_state.get("playoff_prompt_league_id")
        _prompt_stage = st.session_state.get("playoff_prompt_stage")

        if _prompt_lid and _prompt_stage:
            st.markdown("---")
            if _prompt_stage == "ask":
                st.info("League created! Would you like to set up playoffs now?")
                col1, col2 = st.columns(2)
                if col1.button("🏆 Set Up Playoffs Now", key="prompt_setup_playoffs"):
                    st.session_state["playoff_prompt_stage"] = "bracket"
                    st.experimental_rerun()
                if col2.button("⏩ Skip for Now", key="prompt_skip_playoffs"):
                    st.session_state["playoff_prompt_league_id"] = None
                    st.session_state["playoff_prompt_stage"] = None
                    st.experimental_rerun()

            elif _prompt_stage == "bracket":
                st.markdown("#### 🏆 Playoff Bracket Configuration")
                form_vals = playoff_dashboard.render_bracket_config_form(_prompt_lid, key_suffix="inline")
                col1, col2 = st.columns(2)
                if col1.button("💾 Save & Configure Schedule →", key="prompt_save_bracket_next"):
                    try:
                        playoff_dashboard.save_bracket_config(
                            _prompt_lid,
                            form_vals["bracket_format"],
                            form_vals["num_teams_in"],
                            form_vals["num_byes"],
                            form_vals["is_doubleheader"],
                        )
                        st.session_state["playoff_prompt_stage"] = "schedule"
                        st.experimental_rerun()
                    except Exception as e:
                        st.error(f"Error saving bracket config: {e}")
                if col2.button("💾 Save Config, Set Schedule Later", key="prompt_save_bracket_only"):
                    try:
                        playoff_dashboard.save_bracket_config(
                            _prompt_lid,
                            form_vals["bracket_format"],
                            form_vals["num_teams_in"],
                            form_vals["num_byes"],
                            form_vals["is_doubleheader"],
                        )
                        st.session_state["playoff_prompt_league_id"] = None
                        st.session_state["playoff_prompt_stage"] = None
                        st.success("✅ Playoff bracket config saved!")
                        st.experimental_rerun()
                    except Exception as e:
                        st.error(f"Error saving bracket config: {e}")

            elif _prompt_stage == "schedule":
                st.markdown("#### 📅 Playoff Schedule Configuration")
                sched_vals = playoff_dashboard.render_schedule_config_form(_prompt_lid, key_suffix="inline")
                col1, col2 = st.columns(2)
                if col1.button("💾 Save Schedule", key="prompt_save_schedule"):
                    try:
                        playoff_dashboard.save_schedule_config(
                            _prompt_lid,
                            sched_vals["playoff_date"],
                            sched_vals["playoff_rink_id"],
                            sched_vals["start_time"],
                            sched_vals["slot_minutes"],
                            sched_vals["randomize_time"],
                            sched_vals["randomize_rink"],
                            sched_vals["available_times_json"],
                            sched_vals["available_rink_ids_json"],
                        )
                        st.session_state["playoff_prompt_league_id"] = None
                        st.session_state["playoff_prompt_stage"] = None
                        st.success("✅ Playoff configuration complete!")
                        st.experimental_rerun()
                    except Exception as e:
                        st.error(f"Error saving schedule config: {e}")
                if col2.button("⏩ Set Schedule Later", key="prompt_skip_schedule"):
                    st.session_state["playoff_prompt_league_id"] = None
                    st.session_state["playoff_prompt_stage"] = None
                    st.info("Playoff bracket saved. You can configure the schedule in Step 7.")
                    st.experimental_rerun()

    # Step 4: Create Team and Assign Manager
    with st.expander("🛡️ Step 4: Create Team and Assign Manager"):
        leagues = execute_query("""
            SELECT l.league_id, CONCAT(l.league_name, ' @ ', r.rink_name)
            FROM leagues l
            JOIN rinks r ON l.rink_id = r.rink_id
        """, fetch=True)
        league_map = {desc: lid for lid, desc in leagues} if leagues else {}
        selected_league = st.selectbox("Select League", list(league_map.keys()))
        team_name = st.text_input("Team Name", placeholder="e.g., Black Ice", help="Name of the new team joining the league.")
        manager_email = st.text_input("Team Manager Email", placeholder="e.g., manager@email.com", help="Must be an email that belongs to a registered player account.")
        if st.button("Create Team"):
            player_check = execute_query("SELECT player_id FROM players WHERE email = :email", {"email": manager_email}, fetch=True)
            if player_check:
                player_id = player_check[0][0]
                try:
                    execute_query("""
                        INSERT INTO teams (team_name, league_id, manager_id, manager_accepted, roster_submitted)
                        VALUES (:team_name, :league_id, :manager_id, FALSE, FALSE)
                    """, {
                        "team_name": team_name,
                        "league_id": league_map[selected_league],
                        "manager_id": player_id
                    })
                    st.success(f"Team '{team_name}' created. A request has been sent to {manager_email}.")
                except Exception as e:
                    st.error(f"Error creating team: {e}")
            else:
                st.error("❌ Email not found in players table. Manager must have a player account.")

    # Step 5: Submit Team Roster
    with st.expander("📋 Step 5: Submit Team Roster"):
        accepted_teams = execute_query("""
            SELECT t.team_id, t.team_name, l.league_name
            FROM teams t
            JOIN leagues l ON t.league_id = l.league_id
            WHERE t.manager_accepted = TRUE
        """, fetch=True)
        team_map = {f"{name} - {league}": (tid, name) for tid, name, league in accepted_teams}
        if team_map:
            selected_team_label = st.selectbox("Select Accepted Team", list(team_map.keys()))
            selected_team_id, selected_team_name = team_map[selected_team_label]

            st.markdown("#### View or Add Players")
            if st.button(f"📂 View Roster for {selected_team_name}"):
                st.session_state["view_team_roster"] = selected_team_name
                st.experimental_rerun()

            with st.form("roster_form"):
                first_name = st.text_input("Player First Name", placeholder="e.g., Alex")
                last_name = st.text_input("Player Last Name", placeholder="e.g., Ovechkin")
                email = st.text_input("Player Email", placeholder="Required if they have an account")
                jersey_number = st.text_input("Jersey Number", help="e.g., 8 — required for roster submission")
                position = st.text_input("Position", help="e.g., Forward, Goalie — required")
                submit = st.form_submit_button("Add to Roster")
                if submit:
                    if not email or not jersey_number or not position:
                        st.warning("Email, jersey number, and position are required.")
                    else:
                        player = execute_query("SELECT player_id FROM players WHERE email = :email", {"email": email}, fetch=True)
                        if player:
                            player_id = player[0][0]
                            existing_request = execute_query("""
                                SELECT request_id FROM player_team_requests
                                WHERE player_id = :player_id AND team_id = :team_id
                            """, {
                                "player_id": player_id,
                                "team_id": selected_team_id
                            }, fetch=True)
                            if not existing_request:
                                try:
                                    execute_query("""
                                        INSERT INTO player_team_requests (player_id, team_id, jersey_number, position, status)
                                        VALUES (:player_id, :team_id, :jersey_number, :position, 'pending')
                                    """, {
                                        "player_id": player_id,
                                        "team_id": selected_team_id,
                                        "jersey_number": jersey_number,
                                        "position": position
                                    })
                                    st.success("✅ Join request sent to player.")
                                except Exception as e:
                                    st.error(f"Error sending request: {e}")
                            else:
                                st.warning("⚠️ This player already has a pending request for this team.")
                        else:
                            try:
                                execute_query("""
                                    INSERT INTO player_teams (player_id, team_id, jersey_number, first_name, last_name, team_name, position, email)
                                    VALUES (NULL, :team_id, :jersey_number, :first, :last, :team_name, :position, :email)
                                """, {
                                    "team_id": selected_team_id,
                                    "jersey_number": jersey_number,
                                    "first": first_name,
                                    "last": last_name,
                                    "team_name": selected_team_name,
                                    "position": position,
                                    "email": email
                                })
                                st.success("😶️ Inactive player added to roster.")
                            except Exception as e:
                                st.error(f"Error adding inactive player: {e}")
        else:
            st.info("No teams with accepted managers yet.")

    # Step 7: Playoff Setup
    with st.expander("🏆 Step 7: Playoff Setup (Optional)"):
        leagues_for_playoff = execute_query("SELECT league_id, league_name FROM leagues", fetch=True)
        lp_map = {name: lid for lid, name in leagues_for_playoff} if leagues_for_playoff else {}
        if lp_map:
            sel = st.selectbox("Select League", list(lp_map.keys()), key="playoff_cfg_league")
            playoff_dashboard.render_playoff_config_expander(lp_map[sel])
        else:
            st.info("No leagues created yet.")

    # Step 6: Schedule Builder
    tab1, tab2, tab3 = st.tabs(["➕ Build Schedule", "📅 View All Schedule", "📜 League History"])

    with tab1:
        st.markdown("### ➕ Build Schedule")
        schedule_builder()

        st.markdown("---")
        st.markdown("### 🏆 Playoff Bracket Generator")
        _playoff_leagues = execute_query("SELECT league_id, league_name FROM leagues", fetch=True)
        _playoff_league_map = {name: lid for lid, name in _playoff_leagues} if _playoff_leagues else {}
        if _playoff_league_map:
            _playoff_sel = st.selectbox(
                "Select League for Bracket", list(_playoff_league_map.keys()),
                key="playoff_bracket_league"
            )
            playoff_dashboard.render_playoff_bracket_generator(_playoff_league_map[_playoff_sel])

    with tab2:
        st.markdown("### 📅 View All Schedule")
        render_view_schedule()

    with tab3:
        import league_history
        league_history.render_league_history()


if __name__ == "__main__":
    main()