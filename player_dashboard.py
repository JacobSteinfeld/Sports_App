import streamlit as st
import pandas as pd
import numpy as np
from database import execute_query
import datetime
from collections import defaultdict
from urllib.parse import quote


def show_team_roster(team_name):
    st.subheader(f"📋 Roster for {team_name}")

    # 🧍 Player Roster with stats
    roster_query = """
        SELECT 
            pt.player_id,
            pt.first_name,
            pt.last_name,
            pt.position,
            pt.jersey_number,
            COALESCE(COUNT(ps.game_id), 0) AS games_played,
            COALESCE(SUM(ps.goals), 0) AS goals,
            COALESCE(SUM(ps.assists), 0) AS assists,
            COALESCE(SUM(ps.points), 0) AS points,
            COALESCE(SUM(ps.saves), 0) AS saves,
            COALESCE(SUM(ps.goals_allowed), 0) AS goals_allowed
        FROM player_teams pt
        LEFT JOIN player_stats ps ON pt.player_id = ps.player_id
        WHERE pt.team_name = :team_name
        GROUP BY pt.player_id, pt.first_name, pt.last_name, pt.position, pt.jersey_number
        ORDER BY pt.jersey_number;
    """
    
    players = execute_query(roster_query, {"team_name": team_name}, fetch=True)

    # ✅ Force all rows into tuple format
    players = [tuple(row) for row in players]



    if players:
        df = pd.DataFrame(players, columns=[
            "Player ID", "First Name", "Last Name", "Position", "Jersey #",
            "Games Played", "Goals", "Assists", "Points", "Saves", "Goals Allowed"
        ])
        st.dataframe(df, use_container_width=True)
    else:
        st.info("No players on this roster yet.")


    st.markdown("### 🏆 League Standings")

    # Get league name
    league_query = """
        SELECT l.league_name
        FROM teams t
        JOIN leagues l ON t.league_id = l.league_id
        WHERE t.team_name = :team_name
    """
    league_name = execute_query(league_query, {"team_name": team_name}, fetch=True)
    if not league_name:
        st.warning("League information not found.")
        return
    league_name = league_name[0][0]

    # Updated standings query: combine draws + overtime_draws as ties, calculate points correctly
    standings_query = """
        SELECT 
            t.team_name,
            s.games_played,
            s.wins,
            s.losses,
            (s.draws + s.overtime_draws) AS ties,
            (s.wins * 2 + (s.draws + s.overtime_draws) * 1) AS points,
            s.goals_for,
            s.goals_against,
            s.goal_diff
        FROM standings s
        JOIN teams t ON s.team_id = t.team_id
        JOIN leagues l ON t.league_id = l.league_id
        WHERE l.league_name = :league_name
        ORDER BY points DESC, s.goal_diff DESC
    """
    standings = execute_query(standings_query, {"league_name": league_name}, fetch=True)

    if standings:
        df = pd.DataFrame(standings, columns=[
            "Team", "GP", "W", "L", "T", "PTS", "GF", "GA", "GD"
        ])
        df = df.reset_index(drop=True)

        def highlight_team(row):
            return ['background-color: #d1ecf1' if row["Team"] == team_name else '' for _ in row]

        styled_df = df.style.apply(highlight_team, axis=1)
        st.dataframe(styled_df, use_container_width=True)
    else:
        st.info("No standings available for this league.")
  
        
def show_boxscore(game_id):
    game = execute_query("""
        SELECT g.game_date, ht.team_name, at.team_name,
               g.home_score, g.away_score, g.home_team_id, g.away_team_id
        FROM games g
        JOIN teams ht ON ht.team_id = g.home_team_id
        JOIN teams at ON at.team_id = g.away_team_id
        WHERE g.game_id = :game_id
    """, {"game_id": game_id}, fetch=True)

    if not game:
        st.error("Game not found.")
        return

    date, home_name, away_name, home_score, away_score, home_id, away_id = game[0]
    st.subheader(f"📊 Boxscore — {date}")
    st.markdown(f"## {home_name} **{home_score}** – **{away_score}** {away_name}")
    st.markdown("---")

    def team_stats_df(team_id):
        rows = execute_query("""
            SELECT
                COALESCE(p.first_name || ' ' || p.last_name, ps.player_email) AS player_name,
                ps.goals, ps.assists, ps.points, ps.saves, ps.goals_allowed
            FROM player_stats ps
            LEFT JOIN players p ON p.player_id = ps.player_id
            WHERE ps.game_id = :game_id
              AND ps.player_id IN (
                  SELECT DISTINCT player_id FROM player_teams
                  WHERE team_id = :team_id AND player_id IS NOT NULL
              )
            ORDER BY ps.points DESC, ps.goals DESC
        """, {"game_id": game_id, "team_id": team_id}, fetch=True)

        if not rows:
            return None

        df = pd.DataFrame(rows, columns=["Player", "G", "A", "PTS", "SV", "GA"])
        has_goalie_stats = df["SV"].sum() > 0 or df["GA"].sum() > 0
        if not has_goalie_stats:
            df = df.drop(columns=["SV", "GA"])
        return df

    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"### {home_name}")
        df = team_stats_df(home_id)
        if df is not None:
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("No stats recorded.")
    with col2:
        st.markdown(f"### {away_name}")
        df = team_stats_df(away_id)
        if df is not None:
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("No stats recorded.")


def show_league_standings_and_schedule(league_name):
    st.session_state.setdefault("view_boxscore", None)

    if st.session_state["view_boxscore"]:
        if st.button("🔙 Back to Standings"):
            st.session_state["view_boxscore"] = None
            st.experimental_rerun()
        else:
            show_boxscore(st.session_state["view_boxscore"])
        return

    st.subheader(f"🏆 Standings for {league_name}")

    # Updated standings query
    standings_query = """
        SELECT 
            t.team_name,
            s.games_played,
            s.wins,
            s.losses,
            (s.draws + s.overtime_draws) AS ties,
            (s.wins * 2 + (s.draws + s.overtime_draws) * 1) AS points,
            s.goals_for,
            s.goals_against,
            s.goal_diff
        FROM standings s
        JOIN teams t ON s.team_id = t.team_id
        JOIN leagues l ON t.league_id = l.league_id
        WHERE l.league_name = :league_name
        ORDER BY points DESC, s.goal_diff DESC
    """
    standings = execute_query(standings_query, {"league_name": league_name}, fetch=True)

    if standings:
        df = pd.DataFrame(standings, columns=[
            "Team", "GP", "W", "L", "T", "PTS", "GF", "GA", "GD"
        ])

        # Make team names clickable
        def make_team_link(name):
            
            encoded = quote(name)
            email = st.session_state.get("user_email", "")
            encoded_email = quote(email)
            return f'<a href="/?view_team={encoded}&user_email={encoded_email}" target="_self">{name}</a>'


        df["Team"] = df["Team"].apply(make_team_link)

        # Render markdown table with clickable links
        st.markdown(df.to_markdown(index=False), unsafe_allow_html=True)
    else:
        st.info("No standings available for this league.")

    # Show league schedule
    st.markdown("### 📅 League Schedule")
    schedule_query = """
        SELECT g.game_id, g.game_date, g.game_time, ht.team_name, at.team_name,
               g.status, r.rink_name, g.home_score, g.away_score
        FROM games g
        JOIN teams ht ON g.home_team_id = ht.team_id
        JOIN teams at ON g.away_team_id = at.team_id
        JOIN rinks r ON g.rink_id = r.rink_id
        JOIN leagues l ON ht.league_id = l.league_id
        WHERE l.league_name = :league_name
        ORDER BY g.game_date, g.game_time
    """
    schedule = execute_query(schedule_query, {"league_name": league_name}, fetch=True)

    # Fetch top point getter per completed game in this league
    top_scorers_query = """
        SELECT DISTINCT ON (ps.game_id)
            ps.game_id,
            COALESCE(p.first_name || ' ' || p.last_name, ps.player_email) AS player_name,
            ps.goals,
            ps.assists,
            ps.points
        FROM player_stats ps
        LEFT JOIN players p ON p.player_id = ps.player_id
        JOIN games g ON g.game_id = ps.game_id
        JOIN leagues l ON g.league_id = l.league_id
        WHERE l.league_name = :league_name AND g.status = 'Completed' AND ps.points > 0
        ORDER BY ps.game_id, ps.points DESC, ps.goals DESC
    """
    top_scorer_rows = execute_query(top_scorers_query, {"league_name": league_name}, fetch=True)
    top_scorers = {row[0]: row[1:] for row in top_scorer_rows} if top_scorer_rows else {}

    if schedule:
        parsed_schedule = []
        for row in schedule:
            game_id, date, time, home, away, status, rink, home_score, away_score = row
            if isinstance(date, str):
                date = datetime.datetime.strptime(date, "%Y-%m-%d").date()
            parsed_schedule.append((game_id, date, time, home, away, status, rink, home_score, away_score))

        parsed_schedule.sort(key=lambda x: (x[1], x[2]))
        season_start = parsed_schedule[0][1]

        week_grouped = defaultdict(list)
        for row in parsed_schedule:
            game_id, date, time, home, away, status, rink, home_score, away_score = row
            week_num = ((date - season_start).days // 7) + 1
            week_grouped[week_num].append(row)

        for week in sorted(week_grouped.keys()):
            st.markdown(f"### 🗓️ Week {week}")
            for game_id, date, time, home, away, status, rink, home_score, away_score in week_grouped[week]:
                if status.lower() == "completed":
                    line = f"**{date}** | {home} **{home_score} – {away_score}** {away} | {rink}"
                    scorer = top_scorers.get(game_id)
                    if scorer:
                        name, goals, assists, points = scorer
                        line += f" | ⭐ **{name}** {goals}G {assists}A"
                    col1, col2 = st.columns([9, 1])
                    col1.markdown(f"- {line}")
                    if col2.button("📊", key=f"boxscore_{game_id}", help="View Boxscore"):
                        st.session_state["view_boxscore"] = game_id
                        st.experimental_rerun()
                else:
                    line = f"**{date}** at **{time}** | {home} vs {away} | {rink} | *{status}*"
                    st.markdown(f"- {line}")
    else:
        st.info("No games scheduled.")

def show_league_player_stats(league_name):
    st.subheader(f"📊 Player Stats for {league_name}")

    stats_query = """
        SELECT 
            pt.team_name,
            pt.first_name,
            pt.last_name,
            pt.position,
            pt.jersey_number,
            COALESCE(COUNT(DISTINCT ps.game_id), 0) AS games_played,
            COALESCE(SUM(CAST(ps.goals AS INT)), 0) AS goals,
            COALESCE(SUM(CAST(ps.assists AS INT)), 0) AS assists,
            COALESCE(SUM(CAST(ps.goals AS INT)), 0) + COALESCE(SUM(CAST(ps.assists AS INT)), 0) AS points,
            COALESCE(SUM(CAST(ps.saves AS INT)), 0) AS saves,
            COALESCE(SUM(CAST(ps.goals_allowed AS INT)), 0) AS goals_allowed
        FROM player_teams pt
        JOIN teams t ON pt.team_name = t.team_name
        JOIN leagues l ON t.league_id = l.league_id
        LEFT JOIN player_stats ps 
            ON (
                pt.player_id IS NOT NULL AND ps.player_id = pt.player_id
            )
            OR (
                pt.email IS NOT NULL AND ps.player_email = pt.email
            )
        WHERE l.league_name = :league_name
        GROUP BY pt.team_name, pt.first_name, pt.last_name, pt.position, pt.jersey_number, pt.email
    """

    players = execute_query(stats_query, {"league_name": league_name}, fetch=True)

    if not players:
        st.info("No player stats available yet.")
        return

    df = pd.DataFrame(players, columns=[
        "Team", "First Name", "Last Name", "Position", "Jersey #",
        "Games Played", "Goals", "Assists", "Points", "Saves", "Goals Allowed"
    ])

    df["PPG"] = np.where(df["Games Played"] > 0,
                         round(df["Points"] / df["Games Played"], 2),
                         0.00)

    df = df[[
        "Team", "First Name", "Last Name", "Position", "Jersey #",
        "Games Played", "Goals", "Assists", "Points", "PPG", "Saves", "Goals Allowed"
    ]]

    teams = sorted(df["Team"].unique())
    positions = sorted(df["Position"].dropna().unique())

    col1, col2, col3 = st.columns([1.2, 1.2, 2])
    selected_team = col1.selectbox("Filter by Team", ["All"] + teams)
    selected_position = col2.selectbox("Filter by Position", ["All"] + positions)
    search_name = col3.text_input("Search by Name", "")

    if selected_team != "All":
        df = df[df["Team"] == selected_team]
    if selected_position != "All":
        df = df[df["Position"] == selected_position]
    if search_name:
        search_lower = search_name.lower()
        df = df[df["First Name"].str.lower().str.contains(search_lower) |
                df["Last Name"].str.lower().str.contains(search_lower)]

    df = df.sort_values(by=["Points", "Last Name", "First Name"],
                        ascending=[False, True, True]).reset_index(drop=True)

    st.dataframe(df, use_container_width=True)




#from players_full_dashboard import main 


def main():     
    st.title("🏒 Player Dashboard")

    # 🔁 Recover user session if lost via link
    query_params = st.experimental_get_query_params()

    if "user_email" not in st.session_state and "user_email" in query_params:
        st.session_state["user_email"] = query_params["user_email"][0]
        st.session_state["user_id"] = query_params["user_email"][0]
        st.session_state["user_name"] = query_params["user_email"][0].split("@")[0]

    # 🔐 Block access if not logged in
    if "user_id" not in st.session_state:
        st.error("You must be logged in to view this page.")
        return

    # Always fetch query params once at the top
    query_params = st.experimental_get_query_params()

    # Restore user session from query param if lost
    if "user_email" not in st.session_state and "user_email" in query_params:
        st.session_state["user_email"] = query_params["user_email"][0]
        st.session_state["user_id"] = query_params["user_email"][0]  # temp fallback
        st.session_state["user_name"] = query_params["user_email"][0].split("@")[0]

    # Restore login requirement
    player_id = st.session_state.get("user_id")
    player_name = st.session_state.get("user_name")
    if not player_id:
        st.error("You must be logged in.")
        return
    
    

    # Handle direct team view from URL
    if "view_team" in query_params:
        team_name = query_params["view_team"][0]
        st.session_state["view_team_roster"] = team_name
        st.experimental_rerun()

    # ✅ Initialize session state keys only once
    st.session_state.setdefault("view_team_roster", None)
    st.session_state.setdefault("view_league_standings", None)
    st.session_state.setdefault("pending_manager_team", None)
    st.session_state.setdefault("view_player_stats", False)
    st.session_state.setdefault("view_player_stats_league", None)

    # View switches
    if st.session_state["view_team_roster"]:
        if st.button("🔙 Back to Dashboard"):
            st.session_state["view_team_roster"] = None
            st.experimental_rerun()
        else:
            show_team_roster(st.session_state["view_team_roster"])
            return

    if st.session_state["view_league_standings"]:
        if st.button("🔙 Back to Dashboard"):
            st.session_state["view_league_standings"] = None
            st.experimental_rerun()
        else:
            show_league_standings_and_schedule(st.session_state["view_league_standings"])
            return

    if st.session_state["view_player_stats"]:
        if st.button("🔙 Back to Dashboard"):
            st.session_state["view_player_stats"] = False
            st.experimental_rerun()
        else:
            show_league_player_stats(st.session_state["view_player_stats_league"])
            return


    # View switches
    if st.session_state["view_team_roster"]:
        if st.button("🔙 Back to Dashboard"):
            st.session_state["view_team_roster"] = None
            st.experimental_rerun()
        else:
            show_team_roster(st.session_state["view_team_roster"])
            return

    if st.session_state["view_league_standings"]:
        if st.button("🔙 Back to Dashboard"):
            st.session_state["view_league_standings"] = None
            st.experimental_rerun()
        else:
            show_league_standings_and_schedule(st.session_state["view_league_standings"])
            return

    if st.session_state["view_player_stats"]:
        if st.button("🔙 Back to Dashboard"):
            st.session_state["view_player_stats"] = False
            st.experimental_rerun()
        else:
            show_league_player_stats(st.session_state["view_player_stats_league"])
            return




    st.subheader(f"Welcome, {player_name}!")

    # Roster review alerts for team managers (new season)
    pending_reviews = execute_query("""
        SELECT DISTINCT t.team_id, t.team_name, l.league_name, l.season_number
        FROM teams t JOIN leagues l ON t.league_id = l.league_id
        WHERE t.manager_id = :pid AND t.roster_review_pending = TRUE
        ORDER BY l.season_number DESC, t.team_name
    """, {"pid": player_id}, fetch=True)

    for rev_team_id, rev_team_name, rev_league_name, rev_season in (pending_reviews or []):
        st.warning(f"⚠️ Season {rev_season} roster review needed for **{rev_team_name}** ({rev_league_name})")
        if st.button(f"📋 Review Roster", key=f"review_{rev_team_id}"):
            st.session_state["view_team_roster"] = rev_team_name
            st.experimental_rerun()

    st.subheader("📋 Your Teams")
    team_query = """
    SELECT DISTINCT t.team_id, t.team_name, l.league_name, r.rink_name, r.rink_id
    FROM teams t
    JOIN leagues l ON t.league_id = l.league_id
    JOIN rinks r ON l.rink_id = r.rink_id
    JOIN player_teams pt ON pt.team_id = t.team_id
    WHERE pt.player_id = :player_id
    ORDER BY l.season_number DESC, t.team_name
    """
    teams = execute_query(team_query, {"player_id": player_id}, fetch=True)

    if teams:
        for team_id, team_name, league_name, rink_name, rink_id in teams:
            col1, col2, col3, col4 = st.columns([3, 3, 3, 3])

            if col1.button(f"Team: {team_name}", key=f"team_{team_id}"):
                st.session_state["view_team_roster"] = team_name
                st.experimental_rerun()

            if col2.button(f"View Standings/Schedule for {league_name}", key=f"standings_{team_id}"):
                st.session_state["view_league_standings"] = league_name
                st.experimental_rerun()

            if col3.button("📊 Player Stats", key=f"stats_{team_id}"):
                st.session_state["view_player_stats_league"] = league_name
                st.session_state["view_player_stats"] = True
                st.experimental_rerun()

            rink_url = execute_query("SELECT rink_url FROM rinks WHERE rink_id = :rink_id", {"rink_id": rink_id}, fetch=True)
            if rink_url and rink_url[0][0]:
                col3.markdown(f"[Rink: {rink_name}]({rink_url[0][0]})", unsafe_allow_html=True)
            else:
                col3.markdown(f"**Rink:** {rink_name}")

        team_ids = [team_id for team_id, *_ in teams]
        placeholders = ",".join([f":tid{i}" for i in range(len(team_ids))])
        team_params = {f"tid{i}": tid for i, tid in enumerate(team_ids)}

        game_query = f"""
            SELECT g.game_id, g.game_date, g.game_time, ht.team_name, at.team_name,
                   g.status, r.rink_name, g.home_score, g.away_score
            FROM games g
            JOIN teams ht ON g.home_team_id = ht.team_id
            JOIN teams at ON g.away_team_id = at.team_id
            JOIN rinks r ON g.rink_id = r.rink_id
            WHERE g.home_team_id IN ({placeholders}) OR g.away_team_id IN ({placeholders})
            ORDER BY g.game_date, g.game_time
        """
        combined_params = {**team_params, **{f"tid{i+len(team_ids)}": tid for i, tid in enumerate(team_ids)}}
        all_games = execute_query(game_query, combined_params, fetch=True)

        # Fetch this player's stats for all games at once
        my_stats_rows = execute_query(
            "SELECT game_id, goals, assists, points, saves, goals_allowed FROM player_stats WHERE player_id = :player_id",
            {"player_id": player_id}, fetch=True
        )
        my_stats = {row[0]: row[1:] for row in my_stats_rows} if my_stats_rows else {}

        completed_games = [g for g in (all_games or []) if g[5].lower() == "completed"]
        upcoming_games  = [g for g in (all_games or []) if g[5].lower() != "completed"]

        if completed_games:
            st.subheader("✅ Completed Games")
            for gid, date, time, home, away, status, rink, home_score, away_score in completed_games:
                score_str = f"**{home_score} - {away_score}**" if home_score is not None else "- -"
                line = f"**{date}** | {home} {score_str} {away} | {rink}"
                stats = my_stats.get(gid)
                if stats:
                    goals, assists, points, saves, goals_allowed = stats
                    stat_parts = [f"G: {goals}", f"A: {assists}", f"PTS: {points}"]
                    if saves or goals_allowed:
                        stat_parts += [f"SV: {saves}", f"GA: {goals_allowed}"]
                    line += f" | Your stats: {', '.join(stat_parts)}"
                st.markdown(f"- {line}")

        st.subheader("📅 Upcoming Games")
        if upcoming_games:
            for gid, date, time, home, away, status, rink, _, _ in upcoming_games:
                st.markdown(f"- **{date}** at **{time}** | {home} vs {away} | {rink} | *{status}*")
        else:
            st.info("No upcoming games scheduled.")
    else:
        st.info("You are not currently on any teams.")

    # 📩 Team Manager Requests
    st.markdown("### 📩 Team Manager Requests")
    if st.session_state["pending_manager_team"]:
        team_id = st.session_state["pending_manager_team"]
        team_name = execute_query("SELECT team_name FROM teams WHERE team_id = :team_id", {"team_id": team_id}, fetch=True)[0][0]
        player_info = execute_query("SELECT first_name, last_name FROM players WHERE player_id = :player_id", {"player_id": player_id}, fetch=True)[0]

        st.success(f"Thanks {player_info[0]}, good luck with {team_name}!")
        with st.form("manager_join_form"):
            jersey_number = st.text_input("Your Jersey Number (Required)")
            position = st.text_input("Your Position (Required)")
            submit = st.form_submit_button("Join Team as Manager")

            if submit and jersey_number and position:
                execute_query("""
                    UPDATE teams SET manager_accepted = TRUE, manager_approval_status = 'approved'
                    WHERE team_id = :team_id
                """, {"team_id": team_id})

                execute_query("""
                    INSERT INTO player_teams (player_id, team_id, jersey_number, position, first_name, last_name, team_name)
                    SELECT :player_id, t.team_id, :jersey_number, :position, :first_name, :last_name, t.team_name
                    FROM teams t
                    WHERE t.team_id = :team_id
                """, {
                    "player_id": player_id,
                    "team_id": team_id,
                    "jersey_number": jersey_number,
                    "position": position,
                    "first_name": player_info[0],
                    "last_name": player_info[1]
                })
                st.session_state["pending_manager_team"] = None
                st.success("✅ You're now on the roster!")
                st.experimental_rerun()
            elif submit:
                st.warning("Please fill in all required fields.")

    else:
        manager_request = execute_query("""
            SELECT team_id, team_name FROM teams
            WHERE manager_id = :player_id AND manager_accepted IS FALSE
        """, {"player_id": player_id}, fetch=True)

        if manager_request:
            for team_id, team_name in manager_request:
                st.info(f"You've been requested to manage **{team_name}**")
                col1, col2 = st.columns(2)
                if col1.button(f"✅ Accept ({team_name})"):
                    st.session_state["pending_manager_team"] = team_id
                    st.experimental_rerun()
                if col2.button(f"❌ Decline ({team_name})"):
                    execute_query("""
                        UPDATE teams SET manager_id = NULL, manager_approval_status = 'declined'
                        WHERE team_id = :team_id
                    """, {"team_id": team_id})
                    st.warning(f"You declined to manage {team_name}.")
                    st.experimental_rerun()
        else:
            st.success("No new manager requests.")

    # 📬 Join Team Requests
    st.markdown("### 👋 Join Team Requests")
    join_requests = execute_query("""
        SELECT r.request_id, t.team_name, r.jersey_number
        FROM player_team_requests r
        JOIN teams t ON r.team_id = t.team_id
        WHERE r.player_id = :player_id AND r.status = 'pending'
    """, {"player_id": player_id}, fetch=True)

    if join_requests:
        for request_id, team_name, jersey in join_requests:
            st.info(f"Pending request to join **{team_name}** as #{jersey}")
            col1, col2 = st.columns(2)
            if col1.button(f"✅ Accept ({team_name})", key=f"accept_{request_id}"):
                execute_query("""
                    INSERT INTO player_teams (player_id, team_id, jersey_number, position, first_name, last_name, team_name)
                    SELECT r.player_id, r.team_id, r.jersey_number, r.position, p.first_name, p.last_name, t.team_name
                    FROM player_team_requests r
                    JOIN players p ON p.player_id = r.player_id
                    JOIN teams t ON t.team_id = r.team_id
                    WHERE r.request_id = :request_id
                """, {"request_id": request_id})
                execute_query("DELETE FROM player_team_requests WHERE request_id = :request_id", {"request_id": request_id})
                st.success(f"✅ You’ve joined {team_name}!")
                st.experimental_rerun()
            if col2.button(f"❌ Decline ({team_name})", key=f"decline_{request_id}"):
                execute_query("DELETE FROM player_team_requests WHERE request_id = :request_id", {"request_id": request_id})
                st.warning(f"Request to join {team_name} declined.")
                st.experimental_rerun()
    else:
        st.success("No new join requests.")

    # 📝 Submit Team Roster
    st.markdown("### 📝 Manage Team Roster")
    managed_teams = execute_query("""
        SELECT t.team_id, t.team_name, l.season_number
        FROM teams t
        JOIN leagues l ON t.league_id = l.league_id
        WHERE t.manager_id = :player_id AND t.manager_accepted = TRUE
        ORDER BY l.season_number DESC, t.team_name
    """, {"player_id": player_id}, fetch=True)

    if managed_teams:
        for team_id, team_name, season_num in managed_teams:
            submitted = execute_query(
                "SELECT roster_submitted FROM teams WHERE team_id = :team_id",
                {"team_id": team_id},
                fetch=True
            )[0][0]

            status_label = "✅ Submitted" if submitted else "📋 Open"
            expander_label = f"{team_name} — Season {season_num} — {status_label}"
            with st.expander(expander_label):
                if not submitted:
                    # Show current roster
                    roster = execute_query("""
                        SELECT first_name, last_name, jersey_number, position, email
                        FROM player_teams
                        WHERE team_id = :team_id
                        ORDER BY jersey_number
                    """, {"team_id": team_id}, fetch=True)

                    if roster:
                        roster_df = pd.DataFrame(roster, columns=["First", "Last", "#", "Position", "Email"])
                        st.dataframe(roster_df, use_container_width=True, hide_index=True)
                    else:
                        st.info("No players on roster yet.")

                    st.markdown("**Add a Player**")
                    with st.form(key=f"roster_form_{team_id}"):
                        first_name = st.text_input("First Name")
                        last_name = st.text_input("Last Name")
                        email = st.text_input("Player Email (required)")
                        jersey_number = st.text_input("Jersey Number (required)")
                        position = st.text_input("Position (required)")

                        submit = st.form_submit_button("Add to Roster")

                        if submit:
                            if not email or not jersey_number or not position:
                                st.warning("All fields are required.")
                            else:
                                existing_player = execute_query(
                                    "SELECT player_id FROM players WHERE email = :email",
                                    {"email": email},
                                    fetch=True
                                )
                                if existing_player:
                                    pid = existing_player[0][0]
                                    duplicate = execute_query("""
                                        SELECT 1 FROM player_team_requests
                                        WHERE player_id = :pid AND team_id = :team_id
                                    """, {"pid": pid, "team_id": team_id}, fetch=True)
                                    if not duplicate:
                                        execute_query("""
                                            INSERT INTO player_team_requests (player_id, team_id, jersey_number, position, status)
                                            VALUES (:pid, :team_id, :jersey_number, :position, 'pending')
                                        """, {
                                            "pid": pid,
                                            "team_id": team_id,
                                            "jersey_number": jersey_number,
                                            "position": position
                                        })
                                        st.success(f"✅ Join request sent to {email}")
                                    else:
                                        st.info("Request already exists.")
                                else:
                                    execute_query("""
                                        INSERT INTO player_teams (player_id, team_id, jersey_number, position, first_name, last_name, email, team_name)
                                        VALUES (NULL, :team_id, :jersey, :position, :first, :last, :email, :team)
                                    """, {
                                        "team_id": team_id,
                                        "jersey": jersey_number,
                                        "position": position,
                                        "first": first_name,
                                        "last": last_name,
                                        "email": email,
                                        "team": team_name
                                    })
                                    st.success(f"✅ {first_name} {last_name} added to {team_name}")

                    if st.button(f"📨 Submit Roster for {team_name}", key=f"submit_roster_{team_id}"):
                        execute_query("""
                            UPDATE teams SET roster_submitted = TRUE, roster_review_pending = FALSE
                            WHERE team_id = :team_id
                        """, {"team_id": team_id})
                        st.success("Roster submitted!")
                        st.experimental_rerun()
                else:
                    # Show read-only roster
                    roster = execute_query("""
                        SELECT first_name, last_name, jersey_number, position, email
                        FROM player_teams
                        WHERE team_id = :team_id
                        ORDER BY jersey_number
                    """, {"team_id": team_id}, fetch=True)

                    if roster:
                        roster_df = pd.DataFrame(roster, columns=["First", "Last", "#", "Position", "Email"])
                        st.dataframe(roster_df, use_container_width=True, hide_index=True)

                    st.success("✅ Roster submitted.")
                    if st.button(f"✏️ Edit Roster for {team_name}", key=f"edit_roster_{team_id}"):
                        execute_query("UPDATE teams SET roster_submitted = FALSE WHERE team_id = :team_id", {"team_id": team_id})
                        st.experimental_rerun()

if __name__ == "__main__":
    main()