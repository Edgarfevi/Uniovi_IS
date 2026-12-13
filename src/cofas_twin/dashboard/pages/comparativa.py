"""Comparación histórica de cubetas entre escenarios de la base BD."""

import plotly.express as px
import streamlit as st

from cofas_twin.data import operations_adapter

st.title("Comparativa de cubetas")
st.caption(
    "Datos simulados de BD. Compara disponibilidad, demanda, cubetas en circulación "
    "y faltantes entre escenarios."
)

try:
    first_day, last_day = operations_adapter.load_analysis_period()
except FileNotFoundError as error:
    st.error(str(error))
    st.stop()

period_columns = st.columns(2)
start = period_columns[0].date_input(
    "Desde", value=first_day.date(), min_value=first_day.date(), max_value=last_day.date()
)
end = period_columns[1].date_input(
    "Hasta", value=last_day.date(), min_value=first_day.date(), max_value=last_day.date()
)
if start > end:
    st.error("La fecha inicial debe ser anterior o igual a la fecha final.")
    st.stop()

summary = operations_adapter.load_scenario_summary()
series = operations_adapter.load_scenario_series(start.isoformat(), end.isoformat())
if series.empty:
    st.info("No hay datos para el rango de fechas seleccionado.")
    st.stop()

st.subheader("Resumen de escenarios")
st.dataframe(
    summary.rename(
        columns={
            "escenario": "Escenario",
            "ciclo_medio_d": "Ciclo medio (días)",
            "ciclo_p50_d": "Ciclo mediano (días)",
            "ciclo_p95_d": "Ciclo p95 (días)",
            "cubetas_faltantes": "Cubetas faltantes",
            "dias_con_falta": "Días con falta",
            "disponibles_medio": "Disponibles medios",
            "fuera_12h_medio": "Fuera del almacén (media)",
        }
    ),
    hide_index=True,
    use_container_width=True,
)

available = px.line(
    series,
    x="fecha",
    y="disponibles_inicio",
    color="escenario",
    markers=True,
    title="Cubetas disponibles al inicio del día",
    labels={
        "fecha": "Fecha",
        "disponibles_inicio": "Cubetas",
        "escenario": "Escenario",
    },
)
st.plotly_chart(available, use_container_width=True)

circulation = series.melt(
    id_vars=["fecha", "escenario"],
    value_vars=["fuera_12h", "en_farmacia_12h", "en_furgoneta_12h"],
    var_name="ubicacion",
    value_name="cubetas",
)
circulation["ubicacion"] = circulation["ubicacion"].map(
    {
        "fuera_12h": "Fuera del almacén",
        "en_farmacia_12h": "En farmacias",
        "en_furgoneta_12h": "En furgonetas",
    }
)
circulation_chart = px.line(
    circulation,
    x="fecha",
    y="cubetas",
    color="ubicacion",
    line_dash="escenario",
    title="Cubetas en circulación a las 12:00",
    labels={
        "fecha": "Fecha",
        "cubetas": "Cubetas",
        "ubicacion": "Ubicación",
        "escenario": "Escenario",
    },
)
st.plotly_chart(circulation_chart, use_container_width=True)

base = series[series["escenario"] == "base"].melt(
    id_vars="fecha",
    value_vars=["pedidas", "asignadas", "faltante"],
    var_name="flujo",
    value_name="cubetas",
)
base["flujo"] = base["flujo"].map(
    {"pedidas": "Pedidas", "asignadas": "Asignadas", "faltante": "Faltantes"}
)
flow_chart = px.bar(
    base,
    x="fecha",
    y="cubetas",
    color="flujo",
    barmode="group",
    title="Demanda y cubetas servidas · escenario base",
    labels={"fecha": "Fecha", "cubetas": "Cubetas", "flujo": "Flujo"},
)
st.plotly_chart(flow_chart, use_container_width=True)
