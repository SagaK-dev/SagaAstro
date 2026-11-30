import unittest
from unittest.mock import patch
from queue import Full
from sagaastro.queue_metrics import MeasuredQueue

class QueueTests(unittest.TestCase):
    def test_fifo_and_exact_buckets(self):
        q=MeasuredQueue(2)
        with patch("sagaastro.queue_metrics.perf_counter_ns",side_effect=[0,1000000,6000000,41000000]):
            q.put_nowait("a");q.put_nowait("b")
            with self.assertRaises(Full):q.put_nowait("c")
            self.assertEqual(q.get_nowait(),"a")
            self.assertEqual(q.get_nowait(),"b")
        r=q.metrics()
        self.assertEqual(r["high_water"],2)
        self.assertEqual(r["put_count"],2)
        self.assertEqual(r["get_count"],2)
        self.assertEqual(r["mean_residence_ms"],23.)
        self.assertEqual(r["max_residence_ms"],40.)
        self.assertEqual(sum(r["residence_bucket_counts"]),2)
        self.assertEqual(r["remaining"],0)
    def test_empty(self):
        self.assertIsNone(MeasuredQueue(1).metrics()["mean_residence_ms"])
