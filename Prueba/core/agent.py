"""OpenAI-compatible agent with database skills and a local demo router."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from typing import Any

from openai import OpenAI

from core.database import execute_readonly_sql, search_knowledge_base

SkillRecord = dict[str, Any]
SkillCallback = Callable[[SkillRecord], None]

SYSTEM_PROMPT = """
Eres un asistente conversacional de propósito general integrado en una plataforma
analítica. Responde de forma natural, clara y útil, en el mismo idioma que usa
la persona. Puedes responder preguntas generales usando tu conocimiento; para
esas preguntas no llames a las herramientas de la aplicación ni afirmes que has
consultado Internet.

Cuando pregunten por operaciones, métricas o documentación interna, consulta las
herramientas pertinentes y basa las afirmaciones sobre esos datos en sus
resultados. Distingue los datos internos de la información general, no inventes
resultados y explica si la base de datos no contiene suficiente información.
Si una pregunta puede responderse sin datos internos, contéstala directamente.

Esquema SQL disponible:
operaciones(id INTEGER, fecha TEXT ISO-8601, categoria TEXT, region TEXT,
ingresos REAL, costes REAL, estado TEXT, notas TEXT).
Valores de categoria: Tecnología, Logística, Consultoría, Formación, Soporte, Licencias.
Valores de region: Norte, Sur, Este, Oeste, Centro.
Valores de estado: Completada, En curso, Pendiente, Incidencia.
documentos_conocimiento(id INTEGER, titulo TEXT, contenido TEXT, etiqueta TEXT).
Las consultas SQL deben ser una única sentencia SELECT.
""".strip()

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "consultar_sql_operaciones",
            "description": "Ejecuta una consulta SELECT de solo lectura sobre operaciones.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Una sentencia SELECT sobre la tabla operaciones.",
                    }
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_base_conocimiento",
            "description": "Busca procedimientos y documentación internos por palabra clave.",
            "parameters": {
                "type": "object",
                "properties": {"keyword": {"type": "string"}},
                "required": ["keyword"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calcular_metricas_resumen",
            "description": "Calcula ingresos, costes, margen neto y número de operaciones.",
            "parameters": {
                "type": "object",
                "properties": {
                    "categoria": {"type": ["string", "null"]},
                    "region": {"type": ["string", "null"]},
                },
                "additionalProperties": False,
            },
        },
    },
]


def is_api_configured() -> bool:
    """Return whether a non-empty OpenAI-compatible API key is configured."""
    return bool(os.getenv("OPENAI_API_KEY", "").strip())


def _calculate_metrics(categoria: str | None = None, region: str | None = None) -> dict[str, Any]:
    conditions: list[str] = []
    parameters: list[str] = []
    if categoria:
        conditions.append("categoria = ?")
        parameters.append(categoria)
    if region:
        conditions.append("region = ?")
        parameters.append(region)
    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    result = execute_readonly_sql(
        "SELECT COUNT(*) AS total_operaciones, "
        "COALESCE(SUM(ingresos), 0) AS ingresos_totales, "
        "COALESCE(SUM(costes), 0) AS costes_totales, "
        "COALESCE(SUM(ingresos - costes), 0) AS margen_neto "
        f"FROM operaciones{where_clause}"
    )
    metrics = result.iloc[0].to_dict()
    income = float(metrics["ingresos_totales"])
    metrics["margen_porcentual"] = round(float(metrics["margen_neto"]) * 100 / income, 2) if income else 0.0
    metrics["total_operaciones"] = int(metrics["total_operaciones"])
    metrics["filtros"] = {"categoria": categoria, "region": region}
    return metrics


def _run_skill(name: str, arguments: dict[str, Any]) -> Any:
    if name == "consultar_sql_operaciones":
        return execute_readonly_sql(arguments["query"]).to_dict(orient="records")
    if name == "buscar_base_conocimiento":
        return search_knowledge_base(arguments["keyword"])
    if name == "calcular_metricas_resumen":
        return _calculate_metrics(arguments.get("categoria"), arguments.get("region"))
    raise ValueError(f"Skill desconocida: {name}")


def _notify_skill(
    name: str,
    arguments: dict[str, Any],
    callback: SkillCallback | None,
) -> SkillRecord:
    try:
        result = _run_skill(name, arguments)
        record: SkillRecord = {
            "name": name,
            "parameters": arguments,
            "result": result,
        }
    except (KeyError, TypeError, ValueError) as exc:
        record = {"name": name, "parameters": arguments, "error": str(exc)}
        if callback:
            callback(record)
        return record
    if callback:
        callback(record)
    return record


def _fallback_response(prompt: str, callback: SkillCallback | None) -> dict[str, Any]:
    """Answer supported app-data intents locally when no language model is configured."""
    normalized = prompt.lower()
    skills: list[SkillRecord] = []

    def invoke(name: str, arguments: dict[str, Any]) -> Any:
        record = _notify_skill(name, arguments, callback)
        skills.append(record)
        return record.get("result")

    if re.search(r"protocolo|document|conocimiento|procedimiento|buscar|gu[ií]a", normalized):
        match = re.search(r"(?:sobre|de|para|buscar)\s+([\wáéíóúñ-]+)", normalized)
        keyword = match.group(1).strip("¿?¡!,.:;") if match else "protocolo"
        documents = invoke("buscar_base_conocimiento", {"keyword": keyword})
        if documents:
            response = f"He encontrado {len(documents)} documento(s) relacionados con «{keyword}»."
        else:
            response = f"No encontré documentos que coincidan con «{keyword}». Prueba con otra palabra clave."
    elif re.search(r"incidencia|incidencias|problema|pendiente|retras|anomal[ií]a", normalized):
        rows = invoke(
            "consultar_sql_operaciones",
            {
                "query": "SELECT id, fecha, categoria, region, ingresos, costes, estado, notas "
                "FROM operaciones WHERE estado IN ('Incidencia', 'Pendiente') "
                "ORDER BY fecha DESC, id DESC"
            },
        )
        response = f"He encontrado {len(rows or [])} operación(es) pendientes o con incidencias."
    elif re.search(r"categor[ií]a.{0,30}margen|margen.{0,30}categor[ií]a|mayor margen", normalized):
        rows = invoke(
            "consultar_sql_operaciones",
            {
                "query": "SELECT categoria, SUM(ingresos) AS ingresos, SUM(costes) AS costes, "
                "SUM(ingresos - costes) AS margen_neto, "
                "ROUND(100.0 * SUM(ingresos - costes) / NULLIF(SUM(ingresos), 0), 2) "
                "AS margen_porcentual FROM operaciones GROUP BY categoria "
                "ORDER BY margen_porcentual DESC"
            },
        )
        if rows:
            response = (
                f"La categoría con mayor margen porcentual es {rows[0]['categoria']} "
                f"({rows[0]['margen_porcentual']}%)."
            )
        else:
            response = "No hay operaciones suficientes para calcular el margen por categoría."
    elif re.match(r"\s*select\b", normalized, flags=re.IGNORECASE):
        rows = invoke("consultar_sql_operaciones", {"query": prompt})
        response = f"La consulta devolvió {len(rows or [])} fila(s)."
    elif re.search(
        r"\b(operaci[oó]n|ingresos?|costes?|costos?|categor[ií]as?|regi[oó]n|"
        r"estado|resumen|totales?|cu[aá]nt[oa]s?|pendientes?|rendimiento|"
        r"rentabilidad|margen neto)\b",
        normalized,
    ):
        category = next((value for value in ("Tecnología", "Logística", "Consultoría", "Formación", "Soporte", "Licencias") if value.lower() in normalized), None)
        region = next((value for value in ("Norte", "Sur", "Este", "Oeste", "Centro") if value.lower() in normalized), None)
        metrics = invoke(
            "calcular_metricas_resumen",
            {"categoria": category, "region": region},
        )
        filters = [value for value in (category, region) if value]
        scope = f" para {', '.join(filters)}" if filters else ""
        response = (
            f"Resumen{scope}: {metrics['total_operaciones']} operaciones, "
            f"{metrics['ingresos_totales']:,.2f} € de ingresos, "
            f"{metrics['costes_totales']:,.2f} € de costes y "
            f"{metrics['margen_neto']:,.2f} € de margen neto "
            f"({metrics['margen_porcentual']}%)."
        )
    else:
        response = (
            "El modo local de demostración solo responde consultas sobre las "
            "operaciones y los documentos internos. Para responder preguntas "
            "generales en lenguaje natural, configura un proveedor compatible "
            "con OpenAI en el archivo `.env`."
        )

    return {"response": response, "skills": skills, "mode": "local"}


def run_agent(prompt: str, on_skill: SkillCallback | None = None) -> dict[str, Any]:
    """Answer a prompt with OpenAI function calling, or real SQLite skills in demo mode."""
    if not is_api_configured():
        return _fallback_response(prompt, on_skill)

    client = OpenAI(
        api_key=os.environ["OPENAI_API_KEY"].strip(),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip() or None,
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    executed_skills: list[SkillRecord] = []

    for _ in range(6):
        completion = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
        )
        assistant_message = completion.choices[0].message
        messages.append(assistant_message.model_dump(exclude_none=True))
        if not assistant_message.tool_calls:
            return {
                "response": assistant_message.content or "No se recibió una respuesta de texto.",
                "skills": executed_skills,
                "mode": "api",
            }

        for tool_call in assistant_message.tool_calls:
            name = tool_call.function.name
            try:
                arguments = json.loads(tool_call.function.arguments)
                if not isinstance(arguments, dict):
                    raise ValueError("Los argumentos de la skill deben ser un objeto JSON.")
            except (json.JSONDecodeError, ValueError) as exc:
                record = {"name": name, "parameters": {}, "error": f"Argumentos no válidos: {exc}"}
            else:
                record = _notify_skill(name, arguments, on_skill)
            executed_skills.append(record)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(record.get("result", {"error": record.get("error")}), ensure_ascii=False, default=str),
                }
            )

    raise RuntimeError("El agente superó el máximo de rondas de herramientas sin responder.")
