"""Focused offline acceptance tests for the isolated final evaluation runner."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_final_evaluation as evaluation


class FinalEvaluationRunnerTests(unittest.TestCase):
    def test_case_and_label_preflight(self):
        report = evaluation.validate()
        self.assertEqual(report["case_count"], 12)
        self.assertEqual(report["expected_status_count"], 13)
        self.assertEqual(report["expected_question_link_count"], 7)
        self.assertTrue(report["labels_separate_from_model_payload"])
        self.assertEqual(report["caps"]["maximum_model_calls"], 25)

    def test_injected_provider_runs_graph_scoped_reassessment_and_scoring(self):
        report = evaluation.offline_self_test()
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["graph_completed_cases"], 12)
        self.assertEqual(report["external_requests"], 0)
        self.assertTrue(all(report["scoped_reassessment"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
