"""SQLite persistence, analytics data access, and knowledge-base search."""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator

import pandas as pd

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "app_database.db"

CATEGORIES = ("Tecnología", "Logística", "Consultoría", "Formación", "Soporte", "Licencias")
REGIONS = ("Norte", "Sur", "Este", "Oeste", "Centro")
STATUSES = ("Completada", "En curso", "Pendiente", "Incidencia")


@contextmanager
def _connection(*, readonly: bool = False) -> Iterator[sqlite3.Connection]:
    """Open and always close a SQLite connection to the application database."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if readonly:
        if not DB_PATH.exists():
            raise FileNotFoundError("La base de datos aún no está inicializada.")
        connection = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True, timeout=10)
    else:
        connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


def init_db() -> None:
    """Create the database schema and seed realistic demo data when tables are empty."""
    with _connection() as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS operaciones (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha TEXT NOT NULL,
                    categoria TEXT NOT NULL,
                    region TEXT NOT NULL,
                    ingresos REAL NOT NULL CHECK (ingresos >= 0),
                    costes REAL NOT NULL CHECK (costes >= 0),
                    estado TEXT NOT NULL,
                    notas TEXT NOT NULL DEFAULT ''
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS documentos_conocimiento (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    titulo TEXT NOT NULL,
                    contenido TEXT NOT NULL,
                    etiqueta TEXT NOT NULL
                )
                """
            )

            if connection.execute("SELECT COUNT(*) FROM operaciones").fetchone()[0] == 0:
                today = date.today()
                samples = [
                    ("Tecnología", "Norte", 18400, 11200, "Completada", "Actualización de plataforma"),
                    ("Logística", "Sur", 12600, 8100, "Completada", "Optimización de rutas"),
                    ("Consultoría", "Centro", 22100, 13900, "En curso", "Diagnóstico de procesos"),
                    ("Formación", "Este", 7600, 3900, "Completada", "Programa de capacitación"),
                    ("Soporte", "Oeste", 5400, 3700, "Incidencia", "Revisión de disponibilidad"),
                    ("Licencias", "Norte", 9800, 5200, "Completada", "Renovación anual"),
                    ("Tecnología", "Sur", 24600, 16800, "En curso", "Integración de sistemas"),
                    ("Logística", "Centro", 14300, 9400, "Pendiente", "Planificación de almacén"),
                    ("Consultoría", "Este", 19300, 11100, "Completada", "Auditoría operativa"),
                    ("Formación", "Oeste", 8900, 5100, "Completada", "Taller de seguridad"),
                    ("Soporte", "Norte", 6200, 4300, "En curso", "Mantenimiento preventivo"),
                    ("Licencias", "Sur", 11700, 5900, "Completada", "Paquete de productividad"),
                    ("Tecnología", "Centro", 27800, 18400, "Incidencia", "Migración de datos"),
                    ("Logística", "Este", 15800, 9700, "Completada", "Gestión de distribución"),
                    ("Consultoría", "Oeste", 20500, 12700, "En curso", "Mejora de indicadores"),
                ]
                rows = []
                for index in range(35):
                    category, region, income, cost, status, note = samples[index % len(samples)]
                    day_offset = (index * 3 + index // 5) % 120
                    adjustment = (index % 4) * 275
                    rows.append(
                        (
                            (today - timedelta(days=day_offset)).isoformat(),
                            category,
                            region,
                            float(income + adjustment),
                            float(cost + adjustment * 0.58),
                            status,
                            f"{note}. Referencia OP-{2026001 + index}.",
                        )
                    )
                connection.executemany(
                    """
                    INSERT INTO operaciones
                        (fecha, categoria, region, ingresos, costes, estado, notas)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )

            if connection.execute("SELECT COUNT(*) FROM documentos_conocimiento").fetchone()[0] == 0:
                documents = [
                    (
                        "Protocolo de gestión de incidencias",
                        "Registrar la incidencia con fecha, servicio afectado e impacto. "
                        "Asignar responsable, comunicar el plazo de resolución y documentar "
                        "la causa raíz y las acciones preventivas al cerrar el caso.",
                        "operaciones",
                    ),
                    (
                        "Procedimiento de revisión de costes",
                        "Comparar los costes reales con el presupuesto aprobado cada mes. "
                        "Investigar desviaciones superiores al 10 por ciento y adjuntar "
                        "justificación y aprobación del responsable financiero.",
                        "finanzas",
                    ),
                    (
                        "Guía de continuidad del servicio",
                        "Ante una interrupción, activar el canal de comunicación, priorizar "
                        "servicios críticos y registrar cada decisión. Validar la recuperación "
                        "con el área solicitante antes de cerrar el incidente.",
                        "continuidad",
                    ),
                    (
                        "Política de protección de datos",
                        "Aplicar el principio de mínimo acceso, evitar datos personales en "
                        "notas operativas y comunicar cualquier exposición al equipo de "
                        "seguridad conforme al procedimiento interno.",
                        "seguridad",
                    ),
                    (
                        "Proceso de aprobación de operaciones",
                        "Toda operación debe incluir categoría, región, ingresos, costes y "
                        "estado. Las operaciones pendientes requieren aprobación del responsable "
                        "de área antes de iniciar la prestación.",
                        "finanzas",
                    ),
                    (
                        "Estándar de calidad de formación",
                        "Definir objetivos medibles, recoger asistencia y evaluación de "
                        "participantes, y publicar un resumen de resultados al finalizar cada "
                        "programa de formación.",
                        "formación",
                    ),
                ]
                connection.executemany(
                    "INSERT INTO documentos_conocimiento (titulo, contenido, etiqueta) VALUES (?, ?, ?)",
                    documents,
                )


def get_operations_df() -> pd.DataFrame:
    """Return all operations ordered from newest to oldest."""
    with _connection(readonly=True) as connection:
        return pd.read_sql_query(
            "SELECT id, fecha, categoria, region, ingresos, costes, estado, notas "
            "FROM operaciones ORDER BY fecha DESC, id DESC",
            connection,
        )


def execute_readonly_sql(query: str) -> pd.DataFrame:
    """Run exactly one SELECT statement using a read-only connection and authorizer."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("La consulta SQL no puede estar vacía.")
    statement = query.strip()
    if not re.match(r"\ASELECT\b", statement, flags=re.IGNORECASE):
        raise ValueError("Solo se permiten consultas SELECT.")
    if re.search(r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|PRAGMA)\b", statement, flags=re.IGNORECASE):
        raise ValueError("La consulta contiene una operación SQL no permitida.")
    without_trailing_semicolon = statement[:-1] if statement.endswith(";") else statement
    if ";" in without_trailing_semicolon:
        raise ValueError("Solo se permite una sentencia SQL.")

    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }
    if hasattr(sqlite3, "SQLITE_RECURSIVE"):
        allowed_actions.add(sqlite3.SQLITE_RECURSIVE)

    def authorize(action: int, arg1: str | None, _arg2: str | None, _db: str | None, _source: str | None) -> int:
        if action in allowed_actions and not (
            action == sqlite3.SQLITE_FUNCTION and (arg1 or "").lower() == "load_extension"
        ):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    with _connection(readonly=True) as connection:
        connection.set_authorizer(authorize)
        try:
            return pd.read_sql_query(statement, connection)
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Consulta SELECT no válida o no permitida: {exc}") from exc


def search_knowledge_base(keyword: str) -> list[dict[str, str | int]]:
    """Search document titles, contents, and labels using a parameterized LIKE query."""
    term = keyword.strip()
    if not term:
        return []
    pattern = f"%{term}%"
    with _connection(readonly=True) as connection:
        rows = connection.execute(
            """
            SELECT id, titulo, contenido, etiqueta
            FROM documentos_conocimiento
            WHERE titulo LIKE ? COLLATE NOCASE
               OR contenido LIKE ? COLLATE NOCASE
               OR etiqueta LIKE ? COLLATE NOCASE
            ORDER BY titulo
            LIMIT 10
            """,
            (pattern, pattern, pattern),
        ).fetchall()
    return [dict(row) for row in rows]


def insert_operation(
    fecha: str,
    categoria: str,
    region: str,
    ingresos: float,
    costes: float,
    estado: str,
    notas: str,
) -> None:
    """Insert a validated operation using bound parameters."""
    date.fromisoformat(fecha)
    if categoria not in CATEGORIES:
        raise ValueError("La categoría no es válida.")
    if region not in REGIONS:
        raise ValueError("La región no es válida.")
    if estado not in STATUSES:
        raise ValueError("El estado no es válido.")
    if ingresos < 0 or costes < 0:
        raise ValueError("Ingresos y costes deben ser iguales o mayores que cero.")
    with _connection() as connection:
        with connection:
            connection.execute(
                """
                INSERT INTO operaciones (fecha, categoria, region, ingresos, costes, estado, notas)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (fecha, categoria, region, float(ingresos), float(costes), estado, notas.strip()),
            )


def insert_document(titulo: str, contenido: str, etiqueta: str) -> None:
    """Insert a knowledge-base article after checking its required fields."""
    values = (titulo.strip(), contenido.strip(), etiqueta.strip())
    if not all(values):
        raise ValueError("Título, contenido y etiqueta son obligatorios.")
    with _connection() as connection:
        with connection:
            connection.execute(
                "INSERT INTO documentos_conocimiento (titulo, contenido, etiqueta) VALUES (?, ?, ?)",
                values,
            )
