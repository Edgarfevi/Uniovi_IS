"""Interactive analytics dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from core.database import CATEGORIES, REGIONS, STATUSES, get_operations_df


def _filtered_operations() -> pd.DataFrame:
    operations = get_operations_df()
    filters = st.session_state.active_filters
    if filters["categoria"] != "Todas":
        operations = operations[operations["categoria"] == filters["categoria"]]
    if filters["region"] != "Todas":
        operations = operations[operations["region"] == filters["region"]]
    if filters["estado"] != "Todos":
        operations = operations[operations["estado"] == filters["estado"]]
    return operations


def main() -> None:
    st.title("📊 Dashboard analítico")
    st.caption("Visión general del rendimiento operativo y financiero.")

    defaults = {"categoria": "Todas", "region": "Todas", "estado": "Todos"}
    for key, value in defaults.items():
        st.session_state.active_filters.setdefault(key, value)

    filters_col = st.columns(3)
    filter_options = (
        ("categoria", "Categoría", ["Todas", *CATEGORIES]),
        ("region", "Región", ["Todas", *REGIONS]),
        ("estado", "Estado", ["Todos", *STATUSES]),
    )
    for column, (key, label, options) in zip(filters_col, filter_options):
        current = st.session_state.active_filters[key]
        index = options.index(current) if current in options else 0
        selected = column.selectbox(label, options, index=index, key=f"dashboard_{key}")
        st.session_state.active_filters[key] = selected

    operations = _filtered_operations()
    total_income = float(operations["ingresos"].sum()) if not operations.empty else 0.0
    total_cost = float(operations["costes"].sum()) if not operations.empty else 0.0
    net_margin = total_income - total_cost
    margin_percent = net_margin * 100 / total_income if total_income else 0.0

    kpi_columns = st.columns(4)
    kpi_columns[0].metric("Ingresos Totales", f"€{total_income:,.0f}", border=True)
    kpi_columns[1].metric("Costes Operativos", f"€{total_cost:,.0f}", border=True)
    kpi_columns[2].metric("Margen Neto", f"{margin_percent:.1f}%", border=True)
    kpi_columns[3].metric("Total Operaciones", f"{len(operations):,}", border=True)

    chart_left, chart_right = st.columns(2)
    if operations.empty:
        chart_left.info("No hay operaciones para los filtros seleccionados.")
        chart_right.info("No hay operaciones para los filtros seleccionados.")
    else:
        daily = (
            operations.assign(fecha=pd.to_datetime(operations["fecha"]))
            .groupby("fecha", as_index=False)
            .agg(ingresos=("ingresos", "sum"), costes=("costes", "sum"))
            .sort_values("fecha")
        )
        daily["margen"] = daily["ingresos"] - daily["costes"]
        trend = px.area(
            daily,
            x="fecha",
            y=["ingresos", "margen"],
            title="Evolución de ingresos y margen",
            labels={"fecha": "Fecha", "value": "Importe (€)", "variable": "Métrica"},
            color_discrete_sequence=["#3B82F6", "#34D399"],
        )
        trend.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        chart_left.plotly_chart(trend, use_container_width=True)

        grouped = (
            operations.groupby(["categoria", "region"], as_index=False)
            .agg(ingresos=("ingresos", "sum"))
        )
        bars = px.bar(
            grouped,
            x="categoria",
            y="ingresos",
            color="region",
            barmode="group",
            title="Ingresos por categoría y región",
            labels={"categoria": "Categoría", "ingresos": "Ingresos (€)", "region": "Región"},
            color_discrete_sequence=px.colors.qualitative.Safe,
        )
        bars.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        chart_right.plotly_chart(bars, use_container_width=True)

    st.subheader("Últimas operaciones")
    st.dataframe(
        operations.head(12),
        use_container_width=True,
        hide_index=True,
        column_config={
            "ingresos": st.column_config.NumberColumn("Ingresos", format="€%.2f"),
            "costes": st.column_config.NumberColumn("Costes", format="€%.2f"),
        },
    )

    if st.button("Analizar estos datos con IA", type="primary", use_container_width=True):
        active = st.session_state.active_filters
        prompt = (
            "Analiza las operaciones del dashboard con estos filtros: "
            f"categoría={active['categoria']}, región={active['region']}, estado={active['estado']}. "
            "Resume ingresos, costes y margen, y señala cualquier observación relevante."
        )
        st.session_state.pending_prompt = prompt
        st.switch_page("views/chatbot.py")


main()
