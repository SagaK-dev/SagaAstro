import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
from sagaastro.track_analysis import analyze_track
from sagaastro.plate import digest_json
from sagaastro.observe import observe
from sagaastro.capture import Frame
from sagaastro.config import defaults

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class TrackAnalysisTests(unittest.TestCase):
    def test_observe_to_geometry(self):
        import numpy as np
        class Fake:
            def __enter__(self): self.i=0;return self
            def __exit__(self,*args): pass
            def read(self):
                i=self.i;self.i+=1
                if i==12:return None
                image=np.zeros((64,64),dtype=np.uint8)
                if 5<=i<=9: image[31:34,5*i:5*i+3]=220
                return Frame(i,image,"2020-01-01T00:00:00+00:00",i*10000000,i*10.)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"session"
            cfg=defaults()
            snap=dict(profile_id=None,revision=None,config=cfg)
            observe("synthetic",root,snapshot=snap,capture_factory=Fake)
            model=dict(camera=dict(focal_px=100,cx=32,cy=32),orientation=dict(azimuth_deg=0,altitude_deg=0),
                profile_id=None,profile_revision=None,config_sha256=digest_json(cfg),generation=0,
                image_shape=[64,64],camera_motion="FIXED_ASSUMED",apparent_radiants=[])
            r=analyze_track(root,1,model)
            self.assertEqual(r["frames"],list(range(5,10)))
            self.assertEqual(r["geometry"]["diagnostic"],"GEOMETRY_GATE_PASS")
            self.assertIsNone(r["timing"]["angular_speed_deg_s"])
            self.assertEqual(r["shower_membership"],"NOT_ESTABLISHED")
            model["generation"]=1
            with self.assertRaises(ValueError): analyze_track(root,1,model)
