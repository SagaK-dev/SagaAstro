import tempfile,unittest
from pathlib import Path
from sagaastro.progress import ProgressControl,read_progress,request_stop

class ProgressTests(unittest.TestCase):
    def test_local_protocol(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);c=ProgressControl(p,True)
            self.assertFalse(c.stop_requested())
            c.publish(state="RUNNING",processed=1,skipped=5,expected=10,expected_basis="REQUESTED_FRAME_COUNT",force=True)
            self.assertEqual(read_progress(p)["processed_frames"],1)
            request_stop(p);request_stop(p)
            self.assertTrue(c.stop_requested())
            c.publish(state="FINISHED",processed=2,skipped=5,expected=10,expected_basis="REQUESTED_FRAME_COUNT",force=True)
            self.assertEqual(read_progress(p)["state"],"FINISHED")
            self.assertEqual(c.errors,0)
