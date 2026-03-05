import pandas as pd
import streamlit as st
from database import execute_query


def render_league_history():
    st.subheader("📜 League History")

    # --- League group selector ---
    league_names = execute_query("""
        SELECT DISTINCT league_name FROM leagues ORDER BY league_name
    """, fetch=True)
    if not league_names:
        st.info("No leagues found.")
        return

    name_options = [r[0] for r in league_names]
    selected_name = st.selectbox("Select League", name_options, key="hist_league_name")

    # --- Fetch all seasons for this league name ---
    seasons = execute_query("""
        SELECT l.league_id, l.season_number, t.team_name AS champion,
               l.archived
        FROM leagues l
        LEFT JOIN teams t ON t.team_id = l.champion_team_id
        WHERE l.league_name = :name
        ORDER BY l.season_number
    """, {"name": selected_name}, fetch=True)

    if not seasons:
        st.info("No seasons found for this league.")
        return

    # --- Season Cards ---
    st.markdown("### 🏆 Season Summary")
    for league_id, season_num, champion, archived in seasons:
        status = "✅ Archived" if archived else "🟡 Active"
        champion_str = f"🏆 Champion: **{champion}**" if champion else "Champion: TBD"
        with st.expander(f"Season {season_num}  —  {status}  —  {champion_str}"):
            # Top 3 scorers
            top_scorers = execute_query("""
                SELECT pt.first_name, pt.last_name,
                       COUNT(DISTINCT ps.game_id) AS gp,
                       SUM(ps.goals) AS g,
                       SUM(ps.assists) AS a,
                       SUM(ps.goals + ps.assists) AS pts
                FROM player_stats ps
                JOIN player_teams pt ON ps.player_id = pt.player_id
                JOIN games gm ON ps.game_id = gm.game_id
                WHERE gm.league_id = :lid AND ps.player_id IS NOT NULL
                GROUP BY ps.player_id, pt.first_name, pt.last_name
                ORDER BY pts DESC, g DESC
                LIMIT 3
            """, {"lid": league_id}, fetch=True)

            if top_scorers:
                st.markdown("**Top Scorers:**")
                for i, (fn, ln, gp, g, a, pts) in enumerate(top_scorers, 1):
                    st.markdown(f"{i}. {fn} {ln} — {g}G {a}A {pts}PTS ({gp} GP)")

            # Final standings
            standings = execute_query("""
                SELECT t.team_name, s.games_played, s.wins, s.losses,
                       (s.draws + s.overtime_draws) AS ties,
                       (s.wins * 2 + (s.draws + s.overtime_draws)) AS points,
                       s.goals_for, s.goals_against, s.goal_diff
                FROM standings s
                JOIN teams t ON s.team_id = t.team_id
                WHERE t.league_id = :lid
                ORDER BY points DESC, s.goal_diff DESC
            """, {"lid": league_id}, fetch=True)

            if standings:
                df = pd.DataFrame(standings, columns=[
                    "Team", "GP", "W", "L", "T", "PTS", "GF", "GA", "GD"
                ])
                st.dataframe(df, use_container_width=True, hide_index=True)

    # --- Head-to-Head Section ---
    st.markdown("---")
    st.markdown("### ⚔️ Head-to-Head Record")

    all_teams = execute_query("""
        SELECT DISTINCT t.team_id, t.team_name
        FROM teams t
        JOIN leagues l ON t.league_id = l.league_id
        WHERE l.league_name = :name
        ORDER BY t.team_name
    """, {"name": selected_name}, fetch=True)

    if all_teams and len(all_teams) >= 2:
        team_options = {name: tid for tid, name in all_teams}
        team_names = list(team_options.keys())

        h2h_col1, h2h_col2 = st.columns(2)
        t1_name = h2h_col1.selectbox("Team 1", team_names, key="h2h_t1")
        t2_name = h2h_col2.selectbox("Team 2", team_names, index=1, key="h2h_t2")
        t1_id = team_options[t1_name]
        t2_id = team_options[t2_name]

        if t1_id != t2_id:
            h2h = execute_query("""
                SELECT
                    SUM(CASE
                        WHEN (g.home_team_id = :t1 AND g.home_score > g.away_score)
                          OR (g.away_team_id = :t1 AND g.away_score > g.home_score)
                        THEN 1 ELSE 0 END) AS t1_wins,
                    SUM(CASE
                        WHEN (g.home_team_id = :t2 AND g.home_score > g.away_score)
                          OR (g.away_team_id = :t2 AND g.away_score > g.home_score)
                        THEN 1 ELSE 0 END) AS t2_wins,
                    SUM(CASE WHEN g.home_score = g.away_score THEN 1 ELSE 0 END) AS ties
                FROM games g
                JOIN leagues l ON g.league_id = l.league_id
                WHERE l.league_name = :lname
                  AND g.status = 'Completed'
                  AND ((g.home_team_id = :t1 AND g.away_team_id = :t2)
                    OR (g.home_team_id = :t2 AND g.away_team_id = :t1))
            """, {"t1": t1_id, "t2": t2_id, "lname": selected_name}, fetch=True)

            if h2h and h2h[0][0] is not None:
                t1_w, t2_w, ties = h2h[0]
                st.markdown(
                    f"**{t1_name}** {t1_w or 0}W – {ties or 0}T – {t2_w or 0}W **{t2_name}**"
                )

                # Game log
                game_log = execute_query("""
                    SELECT l.season_number, g.game_date,
                           ht.team_name, at.team_name,
                           g.home_score, g.away_score
                    FROM games g
                    JOIN teams ht ON g.home_team_id = ht.team_id
                    JOIN teams at ON g.away_team_id = at.team_id
                    JOIN leagues l ON g.league_id = l.league_id
                    WHERE l.league_name = :lname
                      AND g.status = 'Completed'
                      AND ((g.home_team_id = :t1 AND g.away_team_id = :t2)
                        OR (g.home_team_id = :t2 AND g.away_team_id = :t1))
                    ORDER BY l.season_number, g.game_date
                """, {"t1": t1_id, "t2": t2_id, "lname": selected_name}, fetch=True)

                if game_log:
                    log_df = pd.DataFrame(game_log, columns=[
                        "Season", "Date", "Home", "Away", "Home Score", "Away Score"
                    ])
                    st.dataframe(log_df, use_container_width=True, hide_index=True)
            else:
                st.info("No completed games between these teams.")

    # --- Career Stats Leaderboard ---
    st.markdown("---")
    st.markdown("### 📈 Career Stats Leaderboard")
    st.caption("All seasons combined for this league name")

    career = execute_query("""
        SELECT pt.player_id, pt.first_name, pt.last_name, pt.position,
               COUNT(DISTINCT ps.game_id) AS gp,
               COALESCE(SUM(ps.goals), 0) AS g,
               COALESCE(SUM(ps.assists), 0) AS a,
               COALESCE(SUM(ps.goals + ps.assists), 0) AS pts
        FROM player_teams pt
        JOIN teams t ON pt.team_id = t.team_id
        JOIN leagues l ON t.league_id = l.league_id
        LEFT JOIN player_stats ps ON ps.player_id = pt.player_id
        WHERE l.league_name = :name AND pt.player_id IS NOT NULL
        GROUP BY pt.player_id, pt.first_name, pt.last_name, pt.position
        ORDER BY pts DESC, g DESC
    """, {"name": selected_name}, fetch=True)

    if career:
        career_df = pd.DataFrame(career, columns=[
            "player_id", "First", "Last", "Position", "GP", "G", "A", "PTS"
        ]).drop(columns=["player_id"])

        search_col, pos_col = st.columns([3, 2])
        search = search_col.text_input("Search by name", key="career_search")
        positions = ["All"] + sorted(career_df["Position"].dropna().unique().tolist())
        pos_filter = pos_col.selectbox("Position", positions, key="career_pos")

        if search:
            mask = (
                career_df["First"].str.lower().str.contains(search.lower(), na=False) |
                career_df["Last"].str.lower().str.contains(search.lower(), na=False)
            )
            career_df = career_df[mask]
        if pos_filter != "All":
            career_df = career_df[career_df["Position"] == pos_filter]

        st.dataframe(career_df.reset_index(drop=True), use_container_width=True, hide_index=True)
    else:
        st.info("No career stats available yet.")

    # --- Player vs Team ---
    st.markdown("---")
    st.markdown("### 🎯 Player vs Team")

    all_players = execute_query("""
        SELECT DISTINCT ps.player_id,
               pt.first_name || ' ' || pt.last_name AS player_name
        FROM player_stats ps
        JOIN player_teams pt ON ps.player_id = pt.player_id
        JOIN games g ON ps.game_id = g.game_id
        JOIN leagues l ON g.league_id = l.league_id
        WHERE l.league_name = :name AND ps.player_id IS NOT NULL
        ORDER BY player_name
    """, {"name": selected_name}, fetch=True)

    if all_players and all_teams:
        pv_col1, pv_col2 = st.columns(2)
        player_options = {name: pid for pid, name in all_players}
        sel_player_name = pv_col1.selectbox("Player", list(player_options.keys()), key="pvt_player")
        sel_opp_name = pv_col2.selectbox("Opponent Team", team_names, key="pvt_opp")
        sel_player_id = player_options[sel_player_name]
        sel_opp_id = team_options[sel_opp_name]

        pvt = execute_query("""
            SELECT COALESCE(SUM(ps.goals), 0) AS g,
                   COALESCE(SUM(ps.assists), 0) AS a,
                   COALESCE(SUM(ps.goals + ps.assists), 0) AS pts,
                   COUNT(DISTINCT ps.game_id) AS gp
            FROM player_stats ps
            JOIN games g ON ps.game_id = g.game_id
            JOIN leagues l ON g.league_id = l.league_id
            WHERE ps.player_id = :pid
              AND l.league_name = :lname
              AND (g.home_team_id = :opp OR g.away_team_id = :opp)
        """, {"pid": sel_player_id, "lname": selected_name, "opp": sel_opp_id}, fetch=True)

        if pvt and pvt[0][2] is not None:
            g, a, pts, gp = pvt[0]
            st.markdown(
                f"**{sel_player_name}** vs **{sel_opp_name}**: "
                f"{g}G  {a}A  {pts}PTS  in {gp} game(s)"
            )
        else:
            st.info("No stats found for this combination.")
