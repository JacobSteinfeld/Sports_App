import random
from database import execute_query

def simulate_game(game_id):
    """Simulates a game by assigning random scores and updating standings."""
    
    # Generate random scores
    home_score = random.randint(0, 5)
    away_score = random.randint(0, 5)
    overtime = home_score == away_score and random.choice([True, False])  # Randomly decide if tie game goes to OT

    # ✅ Update the game result in the database
    execute_query("""
        UPDATE games
        SET home_score = :home_score, 
            away_score = :away_score, 
            status = 'Completed', 
            overtime = :overtime
        WHERE game_id = :game_id
    """, {"home_score": home_score, "away_score": away_score, "overtime": overtime, "game_id": game_id})

    # ✅ Update standings based on the new game result
    execute_query("""
        UPDATE standings
        SET 
            wins = wins + (CASE 
                            WHEN t.team_id = g.home_team_id AND g.home_score > g.away_score THEN 1 
                            WHEN t.team_id = g.away_team_id AND g.away_score > g.home_score THEN 1 
                            ELSE 0 END),
            losses = losses + (CASE 
                                WHEN t.team_id = g.home_team_id AND g.home_score < g.away_score THEN 1 
                                WHEN t.team_id = g.away_team_id AND g.away_score < g.home_score THEN 1 
                                ELSE 0 END),
            draws = draws + (CASE 
                                WHEN g.home_score = g.away_score AND NOT g.overtime THEN 1 
                                ELSE 0 END),
            overtime_draws = overtime_draws + (CASE 
                                WHEN g.home_score = g.away_score AND g.overtime THEN 1 
                                ELSE 0 END),
            points = points + (CASE 
                                WHEN (t.team_id = g.home_team_id AND g.home_score > g.away_score) 
                                OR (t.team_id = g.away_team_id AND g.away_score > g.home_score) THEN 2 
                                WHEN g.home_score = g.away_score AND g.overtime THEN 1 
                                WHEN g.home_score = g.away_score THEN 1 
                                ELSE 0 END)
        FROM games g
        JOIN teams t ON (t.team_id = g.home_team_id OR t.team_id = g.away_team_id)
        WHERE g.game_id = :game_id;
    """, {"game_id": game_id})

    print(f"✅ Game {game_id} simulated: {home_score} - {away_score} (OT: {overtime})")

# Example usage
simulate_game(1)  # Simulate a game with ID 1

