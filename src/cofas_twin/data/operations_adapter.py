"""Consultas de solo lectura a la base simulada de operaciones de BD/."""

from pathlib import Path

import duckdb
import pandas as pd

DB_PATH = Path(__file__).resolve().parents[3] / "BD" / "cofas_sim.duckdb"


def _query(sql: str, parameters: tuple = ()) -> pd.DataFrame:
    if not DB_PATH.is_file():
        raise FileNotFoundError(
            f"No se encuentra la base de datos {DB_PATH}. "
            "Genérala desde la raíz del proyecto con: "
            "python BD/generar_datos.py --salida BD/cofas_sim.duckdb"
        )

    connection = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        return connection.execute(sql, parameters).fetchdf()
    finally:
        connection.close()


def load_analysis_period() -> tuple[pd.Timestamp, pd.Timestamp]:
    """Devuelve el primer y último día analizable, excluyendo el calentamiento."""
    period = _query(
        """
        SELECT min(fecha) AS inicio, max(fecha) AS fin
        FROM metricas_dia
        WHERE NOT es_arranque
        """
    ).iloc[0]
    return pd.Timestamp(period["inicio"]), pd.Timestamp(period["fin"])


def load_scenario_summary() -> pd.DataFrame:
    """Resumen agregado de los escenarios optimista, base y pesimista."""
    return _query("SELECT * FROM escenarios_resumen ORDER BY escenario")


def load_scenario_series(start: str, end: str) -> pd.DataFrame:
    """Serie comparativa para un rango de fechas, sin los días de calentamiento."""
    return _query(
        """
        SELECT fecha, escenario, tipo_dia, pedidas, asignadas, faltante,
               disponibles_inicio, fuera_12h, en_farmacia_12h, en_furgoneta_12h
        FROM escenarios
        WHERE fecha BETWEEN ? AND ?
        ORDER BY fecha, escenario
        """,
        (pd.Timestamp(start).date(), pd.Timestamp(end).date()),
    )


def load_daily_metrics(day: str) -> pd.DataFrame:
    """Métricas de flota del día, excluyendo el calentamiento."""
    return _query(
        """
        SELECT *
        FROM metricas_dia
        WHERE fecha = ? AND NOT es_arranque
        """,
        (pd.Timestamp(day).date(),),
    )


def load_bucket_snapshot(as_of: pd.Timestamp) -> pd.DataFrame:
    """Última lectura operativa conocida de cada cubeta hasta el instante dado."""
    return _query(
        """
        WITH ultima_lectura AS (
            SELECT cubeta_id, tipo_evento, ts, id_parada, id_transporte
            FROM evento_cubeta
            WHERE ts <= ?
              AND tipo_evento IN (
                  'salida_muelle', 'entregada', 'recogida', 'retorno_almacen',
                  'lavado_entrada', 'lavado_salida'
              )
            QUALIFY row_number() OVER (
                PARTITION BY cubeta_id
                ORDER BY ts DESC, dia_carga DESC, tipo_evento DESC
            ) = 1
        )
        SELECT c.cubeta_id, u.tipo_evento, u.ts, u.id_parada, u.id_transporte
        FROM cubeta AS c
        LEFT JOIN ultima_lectura AS u USING (cubeta_id)
        ORDER BY c.cubeta_id
        """,
        (pd.Timestamp(as_of),),
    )


def load_pharmacies(day: str) -> pd.DataFrame:
    """Farmacias con su inventario a las 12:00 del día seleccionado."""
    return _query(
        """
        SELECT f.cod_farmacia, f.zona, f.latitud_aprox, f.longitud_aprox,
               f.farmacia_grande, f.cubetas_dia_real,
               coalesce(i.cubetas_en_farmacia_12h, 0) AS cubetas_en_farmacia_12h
        FROM farmacia AS f
        LEFT JOIN inventario_farmacia_dia AS i
          ON i.cod_farmacia = f.cod_farmacia AND i.fecha = ?
        ORDER BY f.cod_farmacia
        """,
        (pd.Timestamp(day).date(),),
    )


def load_stops(day: str) -> pd.DataFrame:
    """Paradas y coordenadas aproximadas para reconstruir las rutas del día."""
    return _query(
        """
        SELECT p.id_parada, p.fecha, p.id_transporte, t.reparto, p.orden,
               p.cod_farmacia, f.zona, f.latitud_aprox, f.longitud_aprox,
               p.cubetas_previstas, p.cubetas_asignadas, p.estado,
               p.ts_llegada, p.ts_salida, p.ts_fin_transporte
        FROM parada_dia AS p
        JOIN farmacia AS f USING (cod_farmacia)
        LEFT JOIN transporte AS t USING (id_transporte)
        WHERE p.fecha = ?
        ORDER BY p.id_transporte, p.orden
        """,
        (pd.Timestamp(day).date(),),
    )


def summarize_bucket_states(snapshot: pd.DataFrame) -> dict[str, int | None]:
    """Cuenta estados observados; None indica una fase sin señal en la base."""
    counts = snapshot["tipo_evento"].value_counts()
    return {
        "preparacion": None,
        "muelle_lavado": int(counts.get("retorno_almacen", 0)),
        "muelle_carga": None,
        "disponibles": int(counts.get("lavado_salida", 0)),
        "yendo": int(counts.get("salida_muelle", 0)),
        "farmacias": int(counts.get("entregada", 0)),
        "volviendo": int(counts.get("recogida", 0)),
        "en_lavado": int(counts.get("lavado_entrada", 0)),
        "sin_lectura": int(snapshot["tipo_evento"].isna().sum()),
    }


def summarize_fleet(stops: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Estima estado y siguiente destino de cada furgoneta a partir de sus paradas."""
    as_of = pd.Timestamp(as_of)
    rows = []

    for transport_id, route in stops.groupby("id_transporte", sort=True):
        route = route.sort_values(["ts_llegada", "orden"], kind="stable")
        visited = route[route["estado"] != "no_visitada"]
        active = visited[
            (visited["ts_llegada"] <= as_of) & (as_of <= visited["ts_salida"])
        ]
        previous = visited[visited["ts_salida"] < as_of]
        upcoming = visited[visited["ts_llegada"] > as_of]
        last_stop = previous.iloc[-1] if not previous.empty else None
        next_stop = upcoming.iloc[0] if not upcoming.empty else None
        route_end = route["ts_fin_transporte"].max()

        if not active.empty:
            current_stop = active.iloc[-1]
            state = "En farmacia"
            location = str(current_stop["cod_farmacia"])
            destination = location
        elif not route.empty and as_of < route["ts_llegada"].min():
            state = "Antes del reparto"
            location = "Almacén (estimado)"
            destination = str(next_stop["cod_farmacia"]) if next_stop is not None else "—"
        elif next_stop is not None:
            state = "En reparto · yendo"
            location = (
                str(last_stop["cod_farmacia"])
                if last_stop is not None
                else "Salida del almacén"
            )
            destination = str(next_stop["cod_farmacia"])
        elif as_of <= route_end:
            state = "En reparto · volviendo"
            location = (
                str(last_stop["cod_farmacia"])
                if last_stop is not None
                else "Ubicación no registrada"
            )
            destination = "Almacén"
        else:
            state = "En almacén"
            location = "Almacén"
            destination = "—"

        rows.append(
            {
                "id_transporte": transport_id,
                "reparto": route["reparto"].iloc[0],
                "estado_actual": state,
                "ubicacion_estimada": location,
                "destino": destination,
                "paradas": int(len(route)),
                "paradas_no_visitadas": int((route["estado"] == "no_visitada").sum()),
                "cubetas_previstas": int(route["cubetas_previstas"].sum()),
                "cubetas_asignadas": int(route["cubetas_asignadas"].sum()),
            }
        )

    return pd.DataFrame(rows)


def estimate_transport_position(
    stops: pd.DataFrame, as_of: pd.Timestamp
) -> dict[str, str | float] | None:
    """Interpola una posición aproximada entre paradas con coordenadas conocidas."""
    as_of = pd.Timestamp(as_of)
    route = stops[stops["estado"] != "no_visitada"].sort_values(
        ["ts_llegada", "orden"], kind="stable"
    )
    if route.empty:
        return None

    def position(
        stop: pd.Series, destination: pd.Series, progress: float, state: str
    ) -> dict[str, str | float] | None:
        latitude = stop["latitud_aprox"]
        longitude = stop["longitud_aprox"]
        if pd.isna(latitude) or pd.isna(longitude):
            return None
        destination_latitude = destination["latitud_aprox"]
        destination_longitude = destination["longitud_aprox"]
        if pd.isna(destination_latitude) or pd.isna(destination_longitude):
            return None
        return {
            "latitud_aprox": float(latitude),
            "longitud_aprox": float(longitude),
            "destino_latitud_aprox": float(destination_latitude),
            "destino_longitud_aprox": float(destination_longitude),
            "origen": str(stop["cod_farmacia"]),
            "destino": str(destination["cod_farmacia"]),
            "progreso": progress,
            "estado": state,
        }

    active = route[
        (route["ts_llegada"] <= as_of) & (as_of <= route["ts_salida"])
    ]
    if not active.empty:
        stop = active.iloc[-1]
        return position(stop, stop, 1.0, "En farmacia")

    previous = route[route["ts_salida"] < as_of]
    upcoming = route[route["ts_llegada"] > as_of]
    if previous.empty or upcoming.empty:
        return None

    origin = previous.iloc[-1]
    destination = upcoming.iloc[0]
    start = pd.Timestamp(origin["ts_salida"])
    end = pd.Timestamp(destination["ts_llegada"])
    duration = (end - start).total_seconds()
    if duration <= 0 or as_of < start or as_of > end:
        return None

    progress = (as_of - start).total_seconds() / duration
    origin_latitude = origin["latitud_aprox"]
    origin_longitude = origin["longitud_aprox"]
    destination_latitude = destination["latitud_aprox"]
    destination_longitude = destination["longitud_aprox"]
    if any(
        pd.isna(value)
        for value in (
            origin_latitude,
            origin_longitude,
            destination_latitude,
            destination_longitude,
        )
    ):
        return None

    return {
        "latitud_aprox": float(
            origin_latitude + (destination_latitude - origin_latitude) * progress
        ),
        "longitud_aprox": float(
            origin_longitude + (destination_longitude - origin_longitude) * progress
        ),
        "destino_latitud_aprox": float(destination_latitude),
        "destino_longitud_aprox": float(destination_longitude),
        "origen": str(origin["cod_farmacia"]),
        "destino": str(destination["cod_farmacia"]),
        "progreso": progress,
        "estado": "En ruta (estimada)",
    }
