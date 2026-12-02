import time
import unittest
from unittest.mock import MagicMock, patch

from backend.agent.jev import JevAgent


class JevEvidenceTests(unittest.TestCase):
    def test_missing_freshness_is_not_reported_as_verified_and_latency_includes_assistant(self):
        assistant = MagicMock()

        def explain(*args):
            time.sleep(0.04)
            return "Respuesta", "test-model"

        assistant.explain.side_effect = explain
        assistant.last_execution = None
        with patch("backend.agent.jev.configured_assistant", return_value=(assistant, "test")):
            agent = JevAgent(MagicMock())
            agent.planner.plan_query = MagicMock(return_value=[])
            result = agent.process_query("consulta")
        self.assertEqual(result["evidence"]["data_freshness"], "No verificada")
        self.assertGreaterEqual(result["evidence"]["execution_time_ms"], 35)

    def test_municipal_query_uses_a_station_from_that_municipality(self):
        with patch("backend.agent.jev.configured_assistant", return_value=(None, None)):
            agent = JevAgent(MagicMock())
            agent.toolkit.get_stations = MagicMock(return_value=[{"id": "SAB-1", "name": "Sabaneta"}])
            agent.toolkit.get_latest_observation = MagicMock(return_value={"error": "sin datos"})
            result = agent.process_query("calidad del aire en Sabaneta")
        agent.toolkit.get_stations.assert_called_once_with(municipality="Sabaneta", station_type="air_quality")
        agent.toolkit.get_latest_observation.assert_called_once_with(station_id="SAB-1", variable_id="PM25")
        self.assertIn("sin datos", result["answer"])

    def test_municipal_correlation_without_station_is_explicitly_unavailable(self):
        with patch("backend.agent.jev.configured_assistant", return_value=(None, None)):
            agent = JevAgent(MagicMock())
            agent.toolkit.get_stations = MagicMock(return_value=[])
            agent.toolkit.find_correlations = MagicMock()
            result = agent.process_query("correlación en Caldas")
        agent.toolkit.find_correlations.assert_not_called()
        self.assertIn("municipio solicitado", result["answer"])

    def test_forecast_does_not_claim_uncalibrated_interval_coverage(self):
        with patch("backend.agent.jev.configured_assistant", return_value=(None, None)):
            agent = JevAgent(MagicMock())
            answer = agent._synthesize_answer("pronóstico", {"forecast_variable": {
                "status": "available", "forecast": [{"prediction": 12, "lower": 8, "upper": 16}],
            }}, {})
        self.assertNotIn("95%", answer)
        self.assertIn("No hay un intervalo de incertidumbre calibrado", answer)


if __name__ == "__main__":
    unittest.main()
