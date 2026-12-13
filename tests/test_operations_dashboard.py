import duckdb
import pandas as pd
import pytest

from cofas_twin.data import operations_adapter


def test_missing_bd_database_explains_how_to_generate_it(tmp_path, monkeypatch):
    monkeypatch.setattr(operations_adapter, "DB_PATH", tmp_path / "missing.duckdb")

    with pytest.raises(FileNotFoundError, match="python BD/generar_datos.py"):
        operations_adapter.load_analysis_period()


def test_operations_adapter_reads_bd_tables_and_ignores_non_state_readings(
    tmp_path, monkeypatch
):
    database = tmp_path / "cofas_sim.duckdb"
    connection = duckdb.connect(str(database))
    connection.execute("CREATE TABLE metricas_dia (fecha DATE, es_arranque BOOLEAN)")
    connection.execute(
        "INSERT INTO metricas_dia VALUES ('2026-11-24', false), ('2026-11-23', true)"
    )
    connection.execute("CREATE TABLE cubeta (cubeta_id INTEGER)")
    connection.execute("INSERT INTO cubeta VALUES (1), (2), (3)")
    connection.execute(
        """
        CREATE TABLE evento_cubeta (
            cubeta_id INTEGER, tipo_evento VARCHAR, ts TIMESTAMP,
            id_parada INTEGER, id_transporte VARCHAR, dia_carga INTEGER
        )
        """
    )
    connection.execute(
        """
        INSERT INTO evento_cubeta VALUES
            (1, 'salida_muelle', '2026-11-24 09:00:00', 1, 'T001', 91),
            (1, 'entregada', '2026-11-24 10:00:00', 1, 'T001', 91),
            (2, 'lectura_inesperada', '2026-11-24 11:00:00', 1, 'T001', 91),
            (3, 'lavado_salida', '2026-11-24 11:30:00', 1, 'T001', 91)
        """
    )
    connection.close()
    monkeypatch.setattr(operations_adapter, "DB_PATH", database)

    start, end = operations_adapter.load_analysis_period()
    snapshot = operations_adapter.load_bucket_snapshot(
        pd.Timestamp("2026-11-24 12:00:00")
    )
    counts = operations_adapter.summarize_bucket_states(snapshot)

    assert start == end == pd.Timestamp("2026-11-24")
    assert len(snapshot) == 3
    assert counts["farmacias"] == 1
    assert counts["disponibles"] == 1
    assert counts["sin_lectura"] == 1
    assert counts["preparacion"] is None
    assert counts["muelle_carga"] is None


def test_load_stops_uses_simulation_date_and_joins_route_and_pharmacy(
    tmp_path, monkeypatch
):
    database = tmp_path / "cofas_sim.duckdb"
    connection = duckdb.connect(str(database))
    connection.execute(
        """
        CREATE TABLE parada_dia (
            id_parada INTEGER, fecha DATE, id_transporte VARCHAR, orden INTEGER,
            cod_farmacia VARCHAR, cubetas_previstas INTEGER,
            cubetas_asignadas INTEGER, estado VARCHAR, ts_llegada TIMESTAMP,
            ts_salida TIMESTAMP, ts_fin_transporte TIMESTAMP
        )
        """
    )
    connection.execute(
        """
        INSERT INTO parada_dia VALUES
            (1, '2026-11-24', 'T001', 1, 'F001', 5, 5, 'entregada',
             '2026-11-24 09:00:00', '2026-11-24 09:30:00', '2026-11-24 11:00:00')
        """
    )
    connection.execute(
        """
        CREATE TABLE farmacia (
            cod_farmacia VARCHAR, zona VARCHAR, latitud_aprox DOUBLE,
            longitud_aprox DOUBLE
        )
        """
    )
    connection.execute("INSERT INTO farmacia VALUES ('F001', 'Centro', 43.3, -5.8)")
    connection.execute(
        "CREATE TABLE transporte (id_transporte VARCHAR, reparto VARCHAR)"
    )
    connection.execute("INSERT INTO transporte VALUES ('T001', 'Norte')")
    connection.close()
    monkeypatch.setattr(operations_adapter, "DB_PATH", database)

    stops = operations_adapter.load_stops("2026-11-24")

    assert len(stops) == 1
    assert stops.iloc[0]["cod_farmacia"] == "F001"
    assert stops.iloc[0]["reparto"] == "Norte"


def test_fleet_status_reports_location_and_destination_from_stop_times():
    stops = pd.DataFrame(
        [
            {
                "id_transporte": "T001",
                "reparto": "Norte",
                "orden": 1,
                "cod_farmacia": "F001",
                "estado": "entregada",
                "ts_llegada": pd.Timestamp("2026-11-24 09:00"),
                "ts_salida": pd.Timestamp("2026-11-24 09:30"),
                "ts_fin_transporte": pd.Timestamp("2026-11-24 11:00"),
                "cubetas_previstas": 5,
                "cubetas_asignadas": 5,
            },
            {
                "id_transporte": "T001",
                "reparto": "Norte",
                "orden": 2,
                "cod_farmacia": "F002",
                "estado": "entregada",
                "ts_llegada": pd.Timestamp("2026-11-24 10:00"),
                "ts_salida": pd.Timestamp("2026-11-24 10:30"),
                "ts_fin_transporte": pd.Timestamp("2026-11-24 11:00"),
                "cubetas_previstas": 3,
                "cubetas_asignadas": 2,
            },
        ]
    )

    before_route = operations_adapter.summarize_fleet(
        stops, pd.Timestamp("2026-11-24 08:00")
    ).iloc[0]
    at_stop = operations_adapter.summarize_fleet(
        stops, pd.Timestamp("2026-11-24 09:15")
    ).iloc[0]
    between_stops = operations_adapter.summarize_fleet(
        stops, pd.Timestamp("2026-11-24 09:45")
    ).iloc[0]
    returning = operations_adapter.summarize_fleet(
        stops, pd.Timestamp("2026-11-24 10:45")
    ).iloc[0]
    after_route = operations_adapter.summarize_fleet(
        stops, pd.Timestamp("2026-11-24 12:00")
    ).iloc[0]

    assert before_route["estado_actual"] == "Antes del reparto"
    assert at_stop["ubicacion_estimada"] == "F001"
    assert between_stops["estado_actual"] == "En reparto · yendo"
    assert between_stops["ubicacion_estimada"] == "F001"
    assert between_stops["destino"] == "F002"
    assert returning["estado_actual"] == "En reparto · volviendo"
    assert after_route["estado_actual"] == "En almacén"


def test_transport_position_interpolates_between_known_pharmacy_coordinates():
    stops = pd.DataFrame(
        [
            {
                "id_transporte": "T001",
                "orden": 1,
                "cod_farmacia": "F001",
                "estado": "entregada",
                "ts_llegada": pd.Timestamp("2026-11-24 09:00"),
                "ts_salida": pd.Timestamp("2026-11-24 09:30"),
                "latitud_aprox": 43.3,
                "longitud_aprox": -5.8,
            },
            {
                "id_transporte": "T001",
                "orden": 2,
                "cod_farmacia": "F002",
                "estado": "entregada",
                "ts_llegada": pd.Timestamp("2026-11-24 10:00"),
                "ts_salida": pd.Timestamp("2026-11-24 10:30"),
                "latitud_aprox": 43.5,
                "longitud_aprox": -5.6,
            },
        ]
    )

    position = operations_adapter.estimate_transport_position(
        stops, pd.Timestamp("2026-11-24 09:45")
    )
    later_position = operations_adapter.estimate_transport_position(
        stops, pd.Timestamp("2026-11-24 09:50")
    )

    assert position is not None
    assert later_position is not None
    assert position["latitud_aprox"] == pytest.approx(43.4)
    assert position["longitud_aprox"] == pytest.approx(-5.7)
    assert position["origen"] == "F001"
    assert position["destino"] == "F002"
    assert position["progreso"] == pytest.approx(0.5)
    assert later_position["latitud_aprox"] > position["latitud_aprox"]
    assert later_position["longitud_aprox"] > position["longitud_aprox"]


def test_transport_position_is_missing_outside_known_stop_intervals():
    stops = pd.DataFrame(
        [
            {
                "id_transporte": "T001",
                "orden": 1,
                "cod_farmacia": "F001",
                "estado": "entregada",
                "ts_llegada": pd.Timestamp("2026-11-24 09:00"),
                "ts_salida": pd.Timestamp("2026-11-24 09:30"),
                "latitud_aprox": 43.3,
                "longitud_aprox": -5.8,
            }
        ]
    )

    position = operations_adapter.estimate_transport_position(
        stops, pd.Timestamp("2026-11-24 08:00")
    )

    assert position is None
