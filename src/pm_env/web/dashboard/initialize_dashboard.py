import streamlit as st
from streamlit.delta_generator import DeltaGenerator

style = """
    <style>

    /* Prevent the connection error dialog from showing up after the run finishes */
    div[data-testid="stDialog"] {
        display: none !important;
    }

    /* Enable horizontal scrolling */
    div[data-testid="stHorizontalBlock"] {
        flex-flow: nowrap;
    }

    /* Ensure columns maintain minimum width */
    div[data-testid="stColumn"] {
        min-width: 400px !important;
    }

    </style>
    """


def initialize_dashboard(n_runs: int) -> list[DeltaGenerator]:
    """Initializes the dashboard and returns a list of columns to render the transcripts into."""
    st.set_page_config(page_title="Evaluation Run Events", page_icon="", layout="wide")
    st.markdown(style, unsafe_allow_html=True)

    st.title("Evaluation Run Events")
    transcript_columns = st.columns(n_runs, gap="small")

    return transcript_columns
