"""Asistente conversacional para consultar las métricas de la BD de COFAS."""

import json
from typing import Any

import streamlit as st
from openai import OpenAIError

from cofas_twin.data_agent import is_api_configured, run_agent

st.title("Asistente de datos")
st.caption("Pregunta sobre cubetas, escenarios, farmacias o furgonetas.")
st.info(
    "La fuente es una simulación anonimizada. Las consultas son de solo lectura; "
    "no se usa SQL libre ni se consultan tablas de verdad."
)

if not is_api_configured():
    st.warning(
        "Modo local: responde consultas frecuentes sobre la BD. Para preguntas "
        "libres, configura OPENAI_API_KEY y OPENAI_MODEL como variables de entorno. "
        "No guardes claves en el código ni las compartas en el chat."
    )


def _render_tool(record: dict[str, Any]) -> None:
    with st.expander(f"Consulta de datos: {record['name']}"):
        st.caption(
            "Parámetros: "
            + json.dumps(record.get("parameters", {}), ensure_ascii=False)
        )
        if "error" in record:
            st.error(record["error"])
        else:
            st.json(record.get("result"), expanded=False)


def _render_history() -> None:
    for message in st.session_state.data_agent_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            for record in message.get("tools", []):
                _render_tool(record)


def _process_prompt(prompt: str) -> None:
    st.session_state.data_agent_messages.append(
        {"role": "user", "content": prompt}
    )
    with st.chat_message("user"):
        st.markdown(prompt)

    records: list[dict[str, Any]] = []
    with st.chat_message("assistant"):
        with st.status("Consultando los datos...", expanded=False) as status:
            try:
                result = run_agent(prompt, on_tool=records.append)
            except (FileNotFoundError, ValueError, RuntimeError, OpenAIError) as error:
                status.update(label="No se pudo completar la consulta", state="error")
                st.error(str(error))
                return
            status.update(label="Consulta completada", state="complete")
        st.markdown(result["response"])
        for record in records:
            _render_tool(record)

    st.session_state.data_agent_messages.append(
        {
            "role": "assistant",
            "content": result["response"],
            "tools": result["tools"],
            "mode": result["mode"],
        }
    )


st.session_state.setdefault("data_agent_messages", [])
_render_history()
prompt = st.chat_input(
    "Ejemplos: ¿Cuántas cubetas hay en F0001? · ¿Cómo está T001? · Compara escenarios"
)
if prompt:
    _process_prompt(prompt)
