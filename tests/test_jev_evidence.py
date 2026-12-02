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


if __name__ == "__main__":
    unittest.main()
