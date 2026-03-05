import streamlit as st
st.set_page_config(
    page_title="League App",
    layout="wide",
    initial_sidebar_state="expanded"  # ← Force sidebar open
)

st.title("🏒 Welcome to the Sports League App")
st.write("Use the sidebar to access player stats, team pages, standings, and schedules.")