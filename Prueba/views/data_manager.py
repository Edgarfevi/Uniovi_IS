"""Database management page for operations and knowledge documents."""

from __future__ import annotations

import sqlite3

import pandas as pd
import streamlit as st

from core.database import (
    CATEGORIES,
    DB_PATH,
    REGIONS,
    STATUSES,
    get_operations_df,
    insert_document,
    insert_operation,
)


def _load_documents() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as connection:
        return pd.read_sql_query(
            "SELECT id, titulo, contenido, etiqueta FROM documentos_conocimiento ORDER BY id DESC",
            connection,
        )


def main() -> None:
    st.title("🗄️ Gestión de Base de Datos")
    st.caption(f"Datos locales · `{DB_PATH}`")

    operations_tab, knowledge_tab, system_tab = st.tabs(
        ["Operaciones", "Base de Conocimiento", "Esquema y Sistema"]
    )

    with operations_tab:
        st.subheader("Operaciones registradas")
        st.dataframe(
            get_operations_df(),
            use_container_width=True,
            hide_index=True,
            column_config={
                "ingresos": st.column_config.NumberColumn("Ingresos", format="€%.2f"),
                "costes": st.column_config.NumberColumn("Costes", format="€%.2f"),
            },
        )
        with st.form("new_operation_form", clear_on_submit=True):
            st.markdown("#### Añadir operación")
            fields = st.columns(3)
            fecha = fields[0].date_input("Fecha")
            categoria = fields[1].selectbox("Categoría", CATEGORIES)
            region = fields[2].selectbox("Región", REGIONS)
            values = st.columns(3)
            ingresos = values[0].number_input("Ingresos (€)", min_value=0.0, step=100.0)
            costes = values[1].number_input("Costes (€)", min_value=0.0, step=100.0)
            estado = values[2].selectbox("Estado", STATUSES)
            notas = st.text_area("Notas")
            submitted = st.form_submit_button("Guardar operación", type="primary")
            if submitted:
                insert_operation(fecha.isoformat(), categoria, region, ingresos, costes, estado, notas)
                st.toast("Operación guardada correctamente.", icon="✅")
                st.rerun()

    with knowledge_tab:
        st.subheader("Documentación indexada")
        st.dataframe(_load_documents(), use_container_width=True, hide_index=True)
        with st.form("new_document_form", clear_on_submit=True):
            st.markdown("#### Añadir artículo o protocolo")
            title = st.text_input("Título")
            label = st.text_input("Etiqueta", placeholder="p. ej. operaciones, seguridad")
            content = st.text_area("Contenido", height=160)
            submitted = st.form_submit_button("Guardar documento", type="primary")
            if submitted:
                if not title.strip() or not content.strip() or not label.strip():
                    st.error("Completa el título, el contenido y la etiqueta.")
                else:
                    insert_document(title, content, label)
                    st.toast("Documento añadido a la base de conocimiento.", icon="✅")
                    st.rerun()

    with system_tab:
        st.subheader("Esquema de SQLite")
        with sqlite3.connect(DB_PATH) as connection:
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            for (table_name,) in tables:
                columns = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
                st.markdown(f"**{table_name}**")
                st.dataframe(
                    pd.DataFrame(columns, columns=["cid", "nombre", "tipo", "notnull", "default", "pk"]),
                    use_container_width=True,
                    hide_index=True,
                )
                count = connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
                st.metric(f"Registros en {table_name}", count, border=True)
        st.caption(f"Archivo de base de datos: `{DB_PATH}`")


main()
