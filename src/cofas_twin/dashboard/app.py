"""Punto de entrada multipágina del dashboard de COFAS."""

import streamlit as st

st.set_page_config(page_title="Gemelo digital COFAS", page_icon="📦", layout="wide")

pages = st.navigation(
    {
        "Gemelo digital": [
            st.Page(
                "pages/proyeccion.py",
                title="Proyección",
                icon=":material/monitoring:",
                default=True,
            ),
        ],
        "Operaciones": [
            st.Page(
                "pages/asistente.py",
                title="Asistente de datos",
                icon=":material/smart_toy:",
            ),
            st.Page(
                "pages/comparativa.py",
                title="Comparativa de cubetas",
                icon=":material/stacked_bar_chart:",
            ),
            st.Page(
                "pages/estados.py",
                title="Estados de cubetas",
                icon=":material/inventory_2:",
            ),
            st.Page(
                "pages/flota.py",
                title="Furgonetas y farmacias",
                icon=":material/local_shipping:",
            ),
        ],
    }
)
pages.run()
