import unittest
from importlib.util import find_spec
from sagaastro.detection import TransientDetector

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class EndpointTests(unittest.TestCase):
    def test_streak(self):
        import numpy as np
        d=TransientDetector(history=3)
        bg=np.zeros((64,64),dtype=np.uint8)
        for _ in range(3):d.process(bg)
        image=bg.copy();image[20,10:30]=200
        b=d.process(image).blobs[0]
        self.assertEqual(b.axis_endpoints_xy,((10.,20.),(29.,20.)))
    def test_round_blob(self):
        import numpy as np
        d=TransientDetector(history=3)
        bg=np.zeros((64,64),dtype=np.uint8)
        for _ in range(3):d.process(bg)
        image=bg.copy();image[20:25,10:15]=200
        self.assertIsNone(d.process(image).blobs[0].axis_endpoints_xy)
