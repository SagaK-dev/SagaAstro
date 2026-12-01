import unittest
from importlib.util import find_spec
from sagaastro.png import validate_compression,encode_png

class PolicyTests(unittest.TestCase):
    def test_invalid(self):
        for v in (-1,10,True,1.5,"1"):
            with self.assertRaises(ValueError):validate_compression(v)
    def test_valid(self):
        for v in (None,*range(10)):validate_compression(v)

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class PNGTests(unittest.TestCase):
    def test_lossless_all_levels(self):
        import numpy as np,cv2
        rng=np.random.default_rng(8)
        for shape in ((64,64),(64,64,3)):
            image=rng.integers(0,256,size=shape,dtype=np.uint8)
            for level in (None,0,1,3,9):
                data=encode_png(image,level)
                decoded=cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_UNCHANGED)
                np.testing.assert_array_equal(decoded,image)
    def test_replay_compression_and_timings(self):
        from sagaastro.pipeline_benchmark import benchmark_pipeline
        r=benchmark_pipeline(width=64,height=64,frames=12,png_compression=0)
        self.assertEqual(r["png_compression"],0)
        self.assertEqual(r["integrity"],"CONSISTENT")
        from math import isfinite
        self.assertEqual(r["archive"]["written_frames"],12)
        self.assertEqual(r["capture"]["read_count"],12)
        for value in (r["archive"]["encode_seconds"],r["archive"]["record_seconds"],
                      r["archive"]["submit_queue_wait_seconds"],r["capture"]["read_seconds"],
                      r["capture"]["recorded_queue_wait_seconds"],*r["stage_wall_seconds"].values()):
            self.assertTrue(isfinite(value))
            self.assertGreaterEqual(value,0)
    def test_writer_timing_accumulates(self):
        from unittest.mock import patch
        from sagaastro.writer import ArchiveWorker
        from sagaastro.events import EventRecorder
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import numpy as np
        from itertools import count
        with TemporaryDirectory() as temp:
            r=EventRecorder(Path(temp)/"events",pre=0,post=0)
            w=ArchiveWorker(r,encode_png)
            ticks=count()
            with patch("sagaastro.writer.perf_counter",side_effect=lambda:next(ticks)*.01):
                w.start()
                w.submit(0,np.zeros((32,32),dtype=np.uint8),{},True)
                w.finish("TEST_END")
            result=w.stats()
            self.assertGreater(result["encode_seconds"],0)
            self.assertGreater(result["record_seconds"],0)
            self.assertEqual(result["written_frames"],1)
