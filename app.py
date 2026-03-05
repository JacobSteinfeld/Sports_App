import streamlit as st
from database import execute_query

st.set_page_config(page_title="Sports League Manager", layout="wide")

# Initialize session state
if "page" not in st.session_state:
    st.session_state["page"] = "Login"
if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False
if "user_id" not in st.session_state:
    st.session_state["user_id"] = None
if "user_name" not in st.session_state:
    st.session_state["user_name"] = None
if "account_type" not in st.session_state:
    st.session_state["account_type"] = None
if "create_mode" not in st.session_state:
    st.session_state["create_mode"] = True

# 🏒 HOCKEY BANNER
st.markdown("""
<div style='text-align: center; padding: 20px; border-radius: 10px; background-color: #1f4e79; color: white; font-size: 26px; font-weight: bold;'>
    🏒 Welcome to the Adult League Hockey Hub 🥅<br>
    Manage Teams • Submit Rosters • Track Stats
</div>
""", unsafe_allow_html=True)


def login():
    st.header("🔐 Login to Your Account")
    email = st.text_input("Email", key="login_email")
    password = st.text_input("Password", type="password", key="login_password")
    account_type = st.selectbox("Select Account Type", ["Player", "League Manager", "Scorekeeper"], key="login_type")

    id_column = {
        "Player": "player_id",
        "League Manager": "manager_id",
        "Scorekeeper": "scorekeeper_id"
    }[account_type]

    table_name = account_type.lower().replace(" ", "_") + "s"

    if st.button("Login", key="login_button"):
        query = f"SELECT {id_column}, first_name FROM {table_name} WHERE email = :email AND password_hash = :password"
        result = execute_query(query, {"email": email, "password": password}, fetch=True)

        if result:
            st.session_state.update({
                "logged_in": True,
                "user_id": result[0][0],
                "user_name": result[0][1],
                "account_type": account_type,
                "page": account_type.split()[0].capitalize()
            })
            st.success(f"Welcome, {st.session_state['user_name']}!")

            # 🧊 Onboarding Message for Players
            if account_type == "Player":
                linked_teams = execute_query("""
                    SELECT DISTINCT team_name
                    FROM player_teams
                    WHERE email = :email
                """, {"email": email}, fetch=True)

                if linked_teams:
                    team_list = ", ".join([team[0] for team in linked_teams])
                    st.info(f"🏒 Looks like you're already on a team! Welcome to: {team_list}")

            st.experimental_rerun()
        else:
            st.error("❌ Invalid email or password.")


def create_account():
    st.header("🆕 Create a New Account")

    if st.session_state["create_mode"]:
        first_name = st.text_input("First Name", key="create_first")
        last_name = st.text_input("Last Name", key="create_last")
        email = st.text_input("Email", key="create_email")
        password = st.text_input("Password", type="password", key="create_password")
        account_type = st.selectbox("Select Account Type", ["Player", "League Manager", "Scorekeeper"], key="create_type")

        if st.button("Create Account", key="create_button"):
            table_name = account_type.lower().replace(" ", "_") + "s"

            check_query = f"SELECT 1 FROM {table_name} WHERE email = :email"
            exists = execute_query(check_query, {"email": email}, fetch=True)

            if exists:
                st.warning(f"⚠️ An account with this email already exists as a {account_type}.")
            else:
                try:
                    # Insert account
                    execute_query(f"""
                        INSERT INTO {table_name} (first_name, last_name, email, password_hash)
                        VALUES (:first, :last, :email, :password)
                    """, {
                        "first": first_name,
                        "last": last_name,
                        "email": email,
                        "password": password
                    })

                    # Log the user in right away
                    if account_type == "Player":
                        player_id = execute_query(
                            "SELECT player_id FROM players WHERE email = :email",
                            {"email": email}, fetch=True
                        )[0][0]

                        execute_query("""
                            UPDATE player_teams SET player_id = :player_id
                            WHERE email = :email AND player_id IS NULL
                        """, {
                            "player_id": player_id,
                            "email": email
                        })

                        st.session_state.update({
                            "logged_in": True,
                            "user_id": player_id,
                            "user_name": first_name,
                            "account_type": account_type,
                            "page": "Player"
                        })

                        linked_teams = execute_query("""
                            SELECT DISTINCT team_name
                            FROM player_teams
                            WHERE email = :email
                        """, {"email": email}, fetch=True)

                        if linked_teams:
                            team_list = ", ".join([team[0] for team in linked_teams])
                            st.info(f"🏒 Looks like you're already on a team! Welcome to: {team_list}")

                    elif account_type == "League Manager":
                        manager_id = execute_query(
                            "SELECT manager_id FROM league_managers WHERE email = :email",
                            {"email": email}, fetch=True
                        )[0][0]
                        st.session_state.update({
                            "logged_in": True,
                            "user_id": manager_id,
                            "user_name": first_name,
                            "account_type": account_type,
                            "page": "League"
                        })

                    elif account_type == "Scorekeeper":
                        scorekeeper_id = execute_query(
                            "SELECT scorekeeper_id FROM scorekeepers WHERE email = :email",
                            {"email": email}, fetch=True
                        )[0][0]
                        st.session_state.update({
                            "logged_in": True,
                            "user_id": scorekeeper_id,
                            "user_name": first_name,
                            "account_type": account_type,
                            "page": "Scorekeeper"
                        })

                    st.experimental_rerun()

                except Exception as e:
                    st.error(f"Error creating account: {e}")
    else:
        if st.button("Create Another Account"):
            st.session_state["create_mode"] = True
            st.experimental_rerun()


# Navigation
if st.session_state["page"] == "Login":
    menu = st.sidebar.radio("Navigation", ["Login", "Create Account"])
    if menu == "Login":
        login()
    else:
        create_account()

elif st.session_state["page"] == "Player":
    import player_dashboard
    player_dashboard.main()

elif st.session_state["page"] == "League":
    import league_dashboard
    league_dashboard.main()

elif st.session_state["page"] == "Scorekeeper":
    import scorekeeper_dashboard
    scorekeeper_dashboard.main()

else:
    st.warning("Something went wrong. Returning to login...")
    st.session_state["page"] = "Login"
    st.experimental_rerun()
