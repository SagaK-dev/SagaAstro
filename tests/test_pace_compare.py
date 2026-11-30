import unittest
from unittest.mock import patch
from sagaastro.pace_compare import compare_paced

class PaceCompareTests(unittest.TestCase):
    def test_reports_failure_without_hiding_drops(self):
        def trial(**kw):
            drop=2 if kw["encode_workers"]==1 else 0
            return dict(pattern=kw["pattern"],paced_trial_gate="FAIL" if drop else "PASS",
                        queue_dropped_frames=drop,processed_fps=28 if drop else 30,
                        capture={"queue_metrics":{"max_residence_ms":10}},
                        archive={"queue_metrics":{"max_residence_ms":20}},
                        resources={"sampled_peak_rss_bytes":100})
        with patch("sagaastro.pace_compare.paced_replay",side_effect=trial):
            r=compare_paced(seconds=1,repeats=2,patterns=("dense",))
        self.assertEqual(len(r["trials"]),6)
        self.assertEqual(r["summary"][0]["total_drops"],4)
        self.assertEqual(r["summary"][0]["passed_trials"],0)
        self.assertEqual(r["summary"][1]["passed_trials"],2)
        self.assertEqual(r["stable_hardware_30fps"],"NOT_ESTABLISHED")
    def test_budget(self):
        with self.assertRaises(ValueError):compare_paced(seconds=31)
