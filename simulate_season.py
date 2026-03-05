import random
from database import execute_query

def simulate_season():
    """Simulates an entire season by iterating over all games"""
    games = execute_query("SELECT game_id FROM games WHERE status = 'Scheduled'", fetch=True)

    for game in games:
        game_id = game[0]
        home_score = random.randint(0, 5)
        away_score = random.randint(0, 5)

        # Update game results
        query_update_game = """
            UPDATE games
            SET home_score = :home_score, away_score = :away_score, status = 'Completed'
            WHERE game_id = :game_id
        """
        execute_query(query_update_game, {"home_score": home_score, "away_score": away_score, "game_id": game_id})

        # Update standings with team names
        query_update_standings = """
            UPDATE standings
            SET wins = wins + (CASE WHEN t.team_id = g.home_team_id AND g.home_score > g.away_score THEN 1 
                                    WHEN t.team_id = g.away_team_id AND g.away_score > g.home_score THEN 1 ELSE 0 END),
                losses = losses + (CASE WHEN t.team_id = g.home_team_id AND g.home_score < g.away_score THEN 1 
                                        WHEN t.team_id = g.away_team_id AND g.away_score < g.home_score THEN 1 ELSE 0 END),
                draws = draws + (CASE WHEN g.home_score = g.away_score THEN 1 ELSE 0 END),
                points = points + (CASE 
                                    WHEN (t.team_id = g.home_team_id AND g.home_score > g.away_score) OR 
                                         (t.team_id = g.away_team_id AND g.away_score > g.home_score) THEN 2 
                                    WHEN g.home_score = g.away_score THEN 1 
                                    ELSE 0 
                                  END)
            FROM games g
            JOIN teams t ON (t.team_id = g.home_team_id OR t.team_id = g.away_team_id)
            WHERE g.game_id = :game_id
        """
        execute_query(query_update_standings, {"game_id": game_id})

        # Fetch team names
        query_fetch_teams = """
            SELECT 
                (SELECT team_name FROM teams WHERE team_id = g.home_team_id) AS home_team,
                (SELECT team_name FROM teams WHERE team_id = g.away_team_id) AS away_team
            FROM games g WHERE g.game_id = :game_id
        """
        teams = execute_query(query_fetch_teams, {"game_id": game_id}, fetch=True)

        if teams:
            home_team, away_team = teams[0]
            print(f"✅ Simulated Game {game_id}: {home_team} ({home_score}) - {away_team} ({away_score})")
        else:
            print(f"✅ Simulated Game {game_id}: {home_score} - {away_score}")

    print("🏆 Season Simulation Complete!")

# Run the function
if __name__ == "__main__":
    simulate_season()

