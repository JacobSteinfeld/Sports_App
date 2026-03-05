# init_db.py
from sqlalchemy import create_engine, text

DB_USER = "postgres"
DB_PASSWORD = "scarlet1"
DB_HOST = "localhost"
DB_PORT = "5432"
DB_NAME = "Sports_League"

engine = create_engine(f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

schema_sql = """
-- Drop tables in reverse dependency order
DROP TABLE IF EXISTS player_team_requests CASCADE;
DROP TABLE IF EXISTS player_teams CASCADE;
DROP TABLE IF EXISTS player_stats CASCADE;
DROP TABLE IF EXISTS games CASCADE;
DROP TABLE IF EXISTS standings CASCADE;
DROP TABLE IF EXISTS players CASCADE;
DROP TABLE IF EXISTS teams CASCADE;
DROP TABLE IF EXISTS leagues CASCADE;
DROP TABLE IF EXISTS rinks CASCADE;
DROP TABLE IF EXISTS league_managers CASCADE;

-- Create Rinks Table
CREATE TABLE rinks (
    rink_id SERIAL PRIMARY KEY,
    rink_name VARCHAR(100) UNIQUE NOT NULL
);

-- Create League Managers
CREATE TABLE league_managers (
    manager_id SERIAL PRIMARY KEY,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(100) NOT NULL
);

-- Create Leagues Table
CREATE TABLE leagues (
    league_id SERIAL PRIMARY KEY,
    league_name VARCHAR(100) NOT NULL,
    rink_id INT NOT NULL REFERENCES rinks(rink_id) ON DELETE CASCADE,
    manager_id INT REFERENCES league_managers(manager_id) ON DELETE SET NULL
);

-- Create Players Table
CREATE TABLE players (
    player_id SERIAL PRIMARY KEY,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(100) NOT NULL
);

-- Create Teams Table
CREATE TABLE teams (
    team_id SERIAL PRIMARY KEY,
    team_name VARCHAR(100) NOT NULL,
    league_id INT NOT NULL REFERENCES leagues(league_id) ON DELETE CASCADE,
    manager_id INT REFERENCES players(player_id) ON DELETE SET NULL,
    manager_accepted BOOLEAN DEFAULT FALSE,
    manager_approval_status VARCHAR(20) DEFAULT 'pending',
    roster_submitted BOOLEAN DEFAULT FALSE
);

-- Create Join Requests Table
CREATE TABLE player_team_requests (
    request_id SERIAL PRIMARY KEY,
    player_id INT REFERENCES players(player_id) ON DELETE CASCADE,
    team_id INT REFERENCES teams(team_id) ON DELETE CASCADE,
    jersey_number INT,
    position VARCHAR(20),
    status VARCHAR(20) DEFAULT 'pending'
);

-- Approved player-team relationship
CREATE TABLE player_teams (
    id SERIAL PRIMARY KEY,
    player_id INT REFERENCES players(player_id),
    team_id INT REFERENCES teams(team_id) ON DELETE CASCADE,
    jersey_number INT,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    email VARCHAR(100),
    team_name VARCHAR(100),
    position VARCHAR(20)
);

-- Standings Table
CREATE TABLE standings (
    team_id INT REFERENCES teams(team_id) PRIMARY KEY,
    games_played INT DEFAULT 0,
    wins INT DEFAULT 0,
    losses INT DEFAULT 0,
    draws INT DEFAULT 0,
    overtime_draws INT DEFAULT 0,
    points INT GENERATED ALWAYS AS (wins * 2 + draws + overtime_draws) STORED
);

-- Games Table
CREATE TABLE games (
    game_id SERIAL PRIMARY KEY,
    home_team_id INT REFERENCES teams(team_id),
    away_team_id INT REFERENCES teams(team_id),
    game_date DATE,
    home_score INT DEFAULT 0,
    away_score INT DEFAULT 0,
    status VARCHAR(20) DEFAULT 'Scheduled',
    overtime BOOLEAN DEFAULT FALSE
);

-- Player Stats Table
CREATE TABLE player_stats (
    stat_id SERIAL PRIMARY KEY,
    player_id INT REFERENCES players(player_id),
    game_id INT REFERENCES games(game_id),
    goals INT DEFAULT 0,
    assists INT DEFAULT 0
);
"""

def initialize_database():
    with engine.begin() as conn:
        conn.execute(text(schema_sql))
    print("✅ Database schema initialized!")

if __name__ == "__main__":
    initialize_database()

