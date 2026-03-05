import streamlit as st
import pandas as pd
from database import execute_query

def show_team_roster(team_name):
    st.subheader(f"📋 Roster for {team_name}")

    roster_query = """
        SELECT 
            pt.first_name,
            pt.last_name,
            pt.position,
            pt.jersey_number,
            COALESCE(COUNT(ps.game_id), 0) AS games_played,
            COALESCE(SUM(CAST(ps.goals AS INT)), 0) AS goals,
            COALESCE(SUM(CAST(ps.assists AS INT)), 0) AS assists,
            COALESCE(SUM(CAST(ps.goals AS INT)), 0) + COALESCE(SUM(CAST(ps.assists AS INT)), 0) AS points
        FROM player_teams pt
        LEFT JOIN player_stats ps ON pt.player_id = ps.player_id
        WHERE pt.team_name = :team_name
        GROUP BY pt.first_name, pt.last_name, pt.position, pt.jersey_number
        ORDER BY pt.jersey_number
    """
    players = execute_query(roster_query, {"team_name": team_name}, fetch=True)

    if players:
        df = pd.DataFrame(players, columns=[
            "First Name", "Last Name", "Position", "Jersey #", 
            "Games Played", "Goals", "Assists", "Points"
        ])
        st.dataframe(df, use_container_width=True)
    else:
        st.info("No players on this roster yet.")
