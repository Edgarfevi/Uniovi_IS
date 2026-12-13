"""Main Streamlit router and shared application setup."""

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from core.agent import is_api_configured
from core.database import DB_PATH, init_db

ROOT = Path(__file__).resolve().parent


def load_css() -> None:
    """Inject application styles from assets/styles.css."""
    stylesheet = ROOT / "assets" / "styles.css"
    with stylesheet.open(encoding="utf-8") as css_file:
        st.markdown(f"<style>{css_file.read()}</style>", unsafe_allow_html=True)


load_dotenv(ROOT / ".env")
st.set_page_config(
    page_title="Plataforma Analítica & IA",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)
load_css()
init_db()

st.session_state.setdefault("messages", [])
st.session_state.setdefault(
    "active_filters",
    {"categoria": "Todas", "region": "Todas", "estado": "Todos"},
)
st.session_state.setdefault("pending_prompt", None)

with st.sidebar:
    st.title("📊 Plataforma IA")
    st.caption("Analítica · Operaciones · Conocimiento")
    st.divider()
    st.markdown("**Estado del sistema**")
    st.markdown("🟢 Base de datos local lista" if DB_PATH.exists() else "🔴 Base de datos no disponible")
    st.markdown("🔵 API conectada" if is_api_configured() else "🟡 Modo Local Demo")
    if st.button("Reiniciar conversación", use_container_width=True):
        st.session_state.messages = []
        st.session_state.pending_prompt = None
        st.rerun()

pages = st.navigation(
    {
        "Analítica": [
            st.Page("views/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
            st.Page("views/chatbot.py", title="Asistente IA", icon=":material/smart_toy:"),
        ],
        "Sistema": [
            st.Page("views/data_manager.py", title="Base de Datos", icon=":material/storage:"),
        ],
    }
)
pages.run()
