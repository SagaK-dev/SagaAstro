import tempfile
import unittest
from pathlib import Path
from importlib.util import find_spec
from sagaastro.capture import LocalCapture
from sagaastro.detection import TransientDetector

class MockHandle:
    def __init__(self, opened=True, frames=()):
        self.opened=opened
        self.frames=iter(frames)
        self.released=False
    def isOpened(self):
        return self.opened
    def read(self):
        return next(self.frames,(False,None))
    def get(self,key):
        return 0.0
    def release(self):
        self.released=True

class MockCV:
    CAP_PROP_POS_MSEC=1
    CAP_PROP_FRAME_WIDTH=2
    CAP_PROP_FRAME_HEIGHT=3
    CAP_PROP_FPS=4
    def __init__(self,handle):
        self.handle=handle
    def VideoCapture(self,source):
        return self.handle

class CaptureTests(unittest.TestCase):
    def test_camera_arrival_not_exposure(self):
        h=MockHandle(frames=[(True,object())])
        with LocalCapture(0,cv=MockCV(h)) as source:
            frame=source.read()
            self.assertEqual(frame.index,0)
            self.assertIsNone(frame.exposure_utc)
            self.assertIsNone(frame.media_position_ms)
            with self.assertRaises(OSError):
                source.read()
        self.assertTrue(h.released)

    def test_failed_open_releases(self):
        h=MockHandle(opened=False)
        with self.assertRaises(OSError):
            LocalCapture(0,cv=MockCV(h))
        self.assertTrue(h.released)

    def test_recorded_backend_position_is_not_capture_utc(self):
        with tempfile.TemporaryDirectory() as temp:
            file=Path(temp)/"test.mp4"
            file.touch()
            h=MockHandle(frames=[(True,object())])
            with LocalCapture(file,cv=MockCV(h)) as source:
                frame=source.read()
                self.assertEqual(frame.media_position_ms,0)
                self.assertIsNone(frame.exposure_utc)
                self.assertIsNone(source.read())

    def test_reject_nonlocal_input(self):
        with self.assertRaises((OSError,ValueError)):
            LocalCapture("rtsp://example.invalid/stream",cv=MockCV(MockHandle()))
        with self.assertRaises(ValueError):
            LocalCapture(-1,cv=MockCV(MockHandle()))

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"optional video dependencies absent")
class SyntheticTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.np=np
        self.detector=TransientDetector(history=3)
        self.bg=np.zeros((64,64),dtype=np.uint8)
        self.bg[10,10]=200
        for _ in range(3):
            self.assertEqual(self.detector.process(self.bg).status,"WARMUP")

    def test_stationary_star_no_candidate(self):
        self.assertEqual(self.detector.process(self.bg).blobs,())

    def test_synthetic_streak(self):
        image=self.bg.copy()
        image[30,20:40]=200
        result=self.detector.process(image)
        self.assertEqual(result.status,"PIXEL_CANDIDATES")
        self.assertEqual(len(result.blobs),1)
        self.assertEqual(result.blobs[0].pixels,20)
        self.assertAlmostEqual(result.blobs[0].length_px,19)
        self.assertAlmostEqual(result.blobs[0].linearity,1)

    def test_global_change_flagged_not_classified(self):
        image=self.np.full((64,64),180,dtype=self.np.uint8)
        self.assertEqual(self.detector.process(image).status,"GLOBAL_CHANGE_UNRESOLVED")

    def test_shape_change_resets_background(self):
        self.assertEqual(self.detector.process(self.np.zeros((10,10),dtype=self.np.uint8)).status,"WARMUP")

    def test_high_bit_depth_rejected(self):
        with self.assertRaises(ValueError):
            self.detector.process(self.bg.astype(self.np.uint16))
