import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.agent import run_agent


class AgentTests(unittest.TestCase):
    def test_general_question_uses_model_and_general_system_prompt(self) -> None:
        assistant_message = Mock()
        assistant_message.content = "La fotosíntesis convierte luz en energía química."
        assistant_message.tool_calls = None
        assistant_message.model_dump.return_value = {
            "role": "assistant",
            "content": assistant_message.content,
        }
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=assistant_message)]
        )

        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}),
            patch("core.agent.is_api_configured", return_value=True),
            patch("core.agent.OpenAI", return_value=client),
        ):
            result = run_agent("¿Qué es la fotosíntesis?")

        self.assertEqual(result["mode"], "api")
        self.assertEqual(result["response"], assistant_message.content)
        self.assertEqual(result["skills"], [])
        system_prompt = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        self.assertIn("preguntas generales", system_prompt)

    def test_local_mode_does_not_return_an_unrelated_operations_summary(self) -> None:
        with patch("core.agent.is_api_configured", return_value=False):
            result = run_agent("¿Cuál es la capital de Francia?")

        self.assertEqual(result["mode"], "local")
        self.assertEqual(result["skills"], [])
        self.assertIn("preguntas generales", result["response"])

    def test_local_mode_keeps_supported_operations_summary(self) -> None:
        metrics = {
            "total_operaciones": 2,
            "ingresos_totales": 300.0,
            "costes_totales": 100.0,
            "margen_neto": 200.0,
            "margen_porcentual": 66.67,
            "filtros": {"categoria": None, "region": None},
        }
        with (
            patch("core.agent.is_api_configured", return_value=False),
            patch("core.agent._run_skill", return_value=metrics),
        ):
            result = run_agent("Resumen global de ingresos")

        self.assertEqual(result["mode"], "local")
        self.assertEqual(result["skills"][0]["name"], "calcular_metricas_resumen")
        self.assertIn("2 operaciones", result["response"])


if __name__ == "__main__":
    unittest.main()
