import streamlit as st

def main():
    st.title("📋 Scorekeeper Dashboard")

    # Display scorekeeper options
    st.header("Game Management")
    st.write("As a scorekeeper, you can enter game results and update player stats.")

    # Sidebar navigation
    menu = st.sidebar.radio("Scorekeeper Options", ["Record Game Results", "Update Player Stats"])

    if menu == "Record Game Results":
        st.subheader("Enter Final Scores")
        game_id = st.text_input("Game ID")
        home_score = st.number_input("Home Team Score", min_value=0)
        away_score = st.number_input("Away Team Score", min_value=0)
        if st.button("Submit Scores"):
            st.success(f"Scores updated: Game {game_id} | Home: {home_score} | Away: {away_score}")

    elif menu == "Update Player Stats":
        st.subheader("Update Player Stats for a Game")
        player_id = st.text_input("Player ID")
        goals = st.number_input("Goals", min_value=0)
        assists = st.number_input("Assists", min_value=0)
        if st.button("Submit Stats"):
            st.success(f"Stats updated for Player {player_id}: Goals: {goals}, Assists: {assists}")

if __name__ == "__main__":
    main()
