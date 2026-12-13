import pandas as pd
import pytest

from cofas_twin import data_agent
from cofas_twin.data import operations_adapter


def test_local_agent_answers_pharmacy_questions_without_api(
    monkeypatch,
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        operations_adapter,
        "load_analysis_period",
        lambda: (pd.Timestamp("2026-11-24"), pd.Timestamp("2027-02-21")),
    )
    monkeypatch.setattr(
        operations_adapter,
        "load_pharmacies",
        lambda _day: pd.DataFrame(
            [
                {
                    "cod_farmacia": "F0001",
                    "zona": "OVIEDO",
                    "cubetas_en_farmacia_12h": 23,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        operations_adapter,
        "load_stops",
        lambda _day: pd.DataFrame(
            [{"cod_farmacia": "F0001", "cubetas_asignadas": 4}]
        ),
    )

    answer = data_agent.run_agent("¿Cuántas cubetas hay en F0001?")

    assert answer["mode"] == "local"
    assert "23 cubetas" in answer["response"]
    assert answer["tools"][0]["name"] == "consultar_farmacia"
    assert answer["tools"][0]["result"]["cubetas_asignadas_ese_dia"] == 4


def test_agent_rejects_dates_outside_the_database_period(monkeypatch):
    monkeypatch.setattr(
        operations_adapter,
        "load_analysis_period",
        lambda: (pd.Timestamp("2026-11-24"), pd.Timestamp("2027-02-21")),
    )

    with pytest.raises(ValueError, match="2026-11-24 y 2027-02-21"):
        data_agent._analysis_day("2026-11-23")
