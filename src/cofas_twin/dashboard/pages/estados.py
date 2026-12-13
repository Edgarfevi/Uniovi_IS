"""Estado observado de las cubetas y resumen diario de flota."""

import pandas as pd
import plotly.express as px
import streamlit as st

from cofas_twin.data import operations_adapter

st.title("Estados de cubetas")
st.caption(
    "Una vista rápida del recorrido de las cubetas. El estado se reconstruye "
    "con la última lectura RFID observada hasta las 12:00."
)


@st.cache_data(ttl=600, show_spinner=False)
def _load_bucket_snapshot(as_of: pd.Timestamp) -> pd.DataFrame:
    return operations_adapter.load_bucket_snapshot(as_of)


@st.cache_data(ttl=600, show_spinner=False)
def _load_pharmacies(day: str) -> pd.DataFrame:
    return operations_adapter.load_pharmacies(day)


try:
    first_day, last_day = operations_adapter.load_analysis_period()
except FileNotFoundError as error:
    st.error(str(error))
    st.stop()

selected_day = st.date_input(
    "Día",
    value=last_day.date(),
    min_value=first_day.date(),
    max_value=last_day.date(),
)
day = selected_day.isoformat()
snapshot = _load_bucket_snapshot(pd.Timestamp(f"{day} 12:00:00"))
counts = operations_adapter.summarize_bucket_states(snapshot)

state_labels = {
    "disponibles": "Disponibles",
    "yendo": "Reparto · yendo",
    "farmacias": "En farmacias",
    "volviendo": "Reparto · volviendo",
    "muelle_lavado": "Muelle de lavado",
    "en_lavado": "En lavado",
    "sin_lectura": "Sin lectura",
}
state_colors = {
    "Disponibles": "#10b981",
    "Reparto · yendo": "#2563eb",
    "En farmacias": "#8b5cf6",
    "Reparto · volviendo": "#06b6d4",
    "Muelle de lavado": "#f59e0b",
    "En lavado": "#f97316",
    "Sin lectura": "#94a3b8",
}
known_count = len(snapshot) - counts["sin_lectura"]
coverage = known_count / len(snapshot) if len(snapshot) else 0

summary = st.columns(3)
summary[0].metric("Cubetas en la base", f"{len(snapshot):,}")
summary[1].metric(
    "Con estado conocido",
    f"{known_count:,}",
    f"{coverage:.1%} del total",
)
summary[2].metric("Sin lectura operativa", f"{counts['sin_lectura']:,}")

st.subheader("Recorrido por zonas")
groups = [
    (
        "Almacén",
        [
            (
                "En preparación",
                None,
                "La base no registra un evento individual de preparación.",
            ),
            (
                "Muelle de lavado",
                counts["muelle_lavado"],
                "Última lectura: retorno al almacén.",
            ),
            (
                "Muelle de carga",
                None,
                "La base no registra un evento individual de carga.",
            ),
            (
                "Disponibles",
                counts["disponibles"],
                "Última lectura: salida del túnel de lavado.",
            ),
        ],
    ),
    (
        "Reparto",
        [
            ("Yendo", counts["yendo"], "Última lectura: salida del muelle."),
            ("Volviendo", counts["volviendo"], "Última lectura: recogida."),
        ],
    ),
    (
        "Farmacias y lavado",
        [
            ("En farmacias", counts["farmacias"], "Última lectura: entregada."),
            ("En lavado", counts["en_lavado"], "Última lectura: entrada a lavado."),
        ],
    ),
]

group_columns = st.columns(len(groups))
for column, (title, states) in zip(group_columns, groups):
    with column.container(border=True):
        st.markdown(f"#### {title}")
        for label, count, help_text in states:
            st.metric(label, "Sin dato" if count is None else f"{count:,}", help=help_text)

chart_data = pd.DataFrame(
    [
        {
            "Estado": state_labels[key],
            "Cubetas": counts[key],
        }
        for key in state_labels
    ]
)
chart_columns = st.columns([1.2, 1])
with chart_columns[0]:
    st.subheader("Distribución por estado")
    state_chart = px.bar(
        chart_data.sort_values("Cubetas"),
        x="Cubetas",
        y="Estado",
        color="Estado",
        color_discrete_map=state_colors,
        orientation="h",
        text="Cubetas",
        labels={"Cubetas": "Número de cubetas"},
    )
    state_chart.update_traces(
        texttemplate="%{x:,.0f}",
        textposition="outside",
        cliponaxis=False,
    )
    state_chart.update_layout(
        showlegend=False,
        xaxis={"visible": False},
        yaxis={"title": None},
        margin={"r": 30, "t": 10, "l": 8, "b": 10},
        height=370,
    )
    st.plotly_chart(state_chart, width="stretch")

with chart_columns[1]:
    st.subheader("Cobertura de lecturas")
    donut = px.pie(
        chart_data,
        names="Estado",
        values="Cubetas",
        hole=0.68,
        color="Estado",
        color_discrete_map=state_colors,
    )
    donut.update_traces(
        textinfo="percent",
        hovertemplate="%{label}<br>%{value:,} cubetas<extra></extra>",
        sort=False,
    )
    donut.update_layout(
        annotations=[
            {
                "text": f"<b>{coverage:.0%}</b><br>con estado",
                "x": 0.5,
                "y": 0.5,
                "showarrow": False,
                "font": {"size": 20},
            }
        ],
        legend={"orientation": "h", "y": -0.15},
        margin={"r": 10, "t": 10, "l": 10, "b": 10},
        height=370,
    )
    st.plotly_chart(donut, width="stretch")

st.caption(
    "Los fallos RFID pueden dejar cubetas sin lectura. Preparación y muelle de carga "
    "se muestran como «Sin dato»: la BD no registra esas fases."
)

metrics = operations_adapter.load_daily_metrics(day)
if metrics.empty:
    st.info("No hay métricas de flota para ese día.")
else:
    metric = metrics.iloc[0]
    st.subheader("Fotografía diaria de flota · simulación")
    fleet = st.columns(4)
    fleet[0].metric("Disponibles al inicio", f"{int(metric['disponibles_inicio']):,}")
    fleet[1].metric("Fuera del almacén a las 12:00", f"{int(metric['fuera_12h']):,}")
    fleet[2].metric("En farmacias a las 12:00", f"{int(metric['en_farmacia_12h']):,}")
    fleet[3].metric("En furgonetas a las 12:00", f"{int(metric['en_furgoneta_12h']):,}")

pharmacies = _load_pharmacies(day)
st.subheader("Farmacias con más cubetas · 12:00")
top_pharmacies = pharmacies.nlargest(10, "cubetas_en_farmacia_12h").sort_values(
    "cubetas_en_farmacia_12h"
)
pharmacy_chart = px.bar(
    top_pharmacies,
    x="cubetas_en_farmacia_12h",
    y="cod_farmacia",
    color="cubetas_en_farmacia_12h",
    color_continuous_scale="YlOrRd",
    orientation="h",
    hover_data={"zona": True, "cubetas_en_farmacia_12h": True},
    labels={
        "cod_farmacia": "Farmacia",
        "cubetas_en_farmacia_12h": "Cubetas (simuladas)",
        "zona": "Zona",
    },
)
pharmacy_chart.update_traces(
    texttemplate="%{x:,.0f}",
    textposition="outside",
    cliponaxis=False,
)
pharmacy_chart.update_layout(
    coloraxis_showscale=False,
    xaxis={"visible": False},
    yaxis={"title": None},
    margin={"r": 30, "t": 10, "l": 8, "b": 10},
    height=350,
)
st.plotly_chart(pharmacy_chart, width="stretch")
st.caption(
    "La cantidad por farmacia procede de inventario_farmacia_dia, una fotografía "
    "simulada a las 12:00; no es un recuento RFID en tiempo real."
)
