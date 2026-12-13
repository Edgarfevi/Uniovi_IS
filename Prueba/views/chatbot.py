"""AI assistant page with tool execution details and persistent chat history."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import streamlit as st

from core.agent import is_api_configured, run_agent

SUGGESTIONS = [
    "Resumen global de ingresos",
    "¿Qué categoría tiene mayor margen?",
    "Buscar protocolos en la base de conocimiento",
    "Detectar operaciones con incidencias",
]


def _render_tool_result(result: Any) -> None:
    if isinstance(result, list) and result and all(isinstance(item, dict) for item in result):
        st.dataframe(pd.DataFrame(result), use_container_width=True, hide_index=True)
    elif isinstance(result, dict):
        st.json(result)
    elif result is not None:
        st.write(result)


def _render_history() -> None:
    for message in st.session_state.messages:
        role = message["role"]
        with st.chat_message(role, avatar="🧑‍💼" if role == "user" else "🤖"):
            st.markdown(message["content"])
            if role == "assistant":
                for skill in message.get("skills", []):
                    with st.expander(f"Skill: {skill['name']}"):
                        st.caption(f"Parámetros: {json.dumps(skill.get('parameters', {}), ensure_ascii=False)}")
                        if "error" in skill:
                            st.error(skill["error"])
                        else:
                            _render_tool_result(skill.get("result"))


def _process_prompt(prompt: str) -> None:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="🧑‍💼"):
        st.markdown(prompt)

    skill_records: list[dict[str, Any]] = []

    def show_skill(record: dict[str, Any]) -> None:
        skill_records.append(record)
        st.write(f"**{record['name']}**")
        st.caption(f"Parámetros: {json.dumps(record.get('parameters', {}), ensure_ascii=False)}")
        if "error" in record:
            st.error(record["error"])
        else:
            _render_tool_result(record.get("result"))

    with st.chat_message("assistant", avatar="🤖"):
        with st.status("Consultando herramientas...", expanded=False) as status:
            answer = run_agent(prompt, on_skill=show_skill)
            status.update(label="Análisis completado", state="complete", expanded=False)
        st.markdown(answer["response"])

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": answer["response"],
            "skills": answer["skills"],
            "mode": answer["mode"],
        }
    )


def main() -> None:
    st.title("🤖 Asistente IA")
    api_configured = is_api_configured()
    mode_label = "API conectada" if api_configured else "Modo Local Demo"
    st.caption(f"{mode_label} · Pregunta sobre operaciones o documentación interna.")
    if not api_configured:
        st.info(
            "Para responder preguntas generales, configura `OPENAI_API_KEY`, "
            "`OPENAI_BASE_URL` y `OPENAI_MODEL` en `.env`. Sin proveedor, el "
            "modo demo solo admite consultas limitadas sobre los datos locales."
        )

    suggestion_key = f"quick_prompt_{st.session_state.get('suggestion_nonce', 0)}"
    pills = getattr(st, "pills", None)
    if pills:
        selected = pills("Prueba una pregunta", SUGGESTIONS, selection_mode="single", key=suggestion_key)
    else:
        selected = st.selectbox("Prueba una pregunta", ["Selecciona…", *SUGGESTIONS], key=suggestion_key)
        if selected == "Selecciona…":
            selected = None

    _render_history()
    pending = st.session_state.pop("pending_prompt", None)
    prompt = pending or selected or st.chat_input("Escribe tu pregunta…")
    if prompt:
        if selected:
            st.session_state.suggestion_nonce = st.session_state.get("suggestion_nonce", 0) + 1
        _process_prompt(prompt)


main()
