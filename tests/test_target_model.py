import tempfile,unittest,json
from pathlib import Path
from sagaastro.target_model import make_model,save_model

class ModelTests(unittest.TestCase):
    def test_explicit_intrinsics_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"model.json";camera=dict(focal_px=200,cx=150,cy=150,max_theta_deg=70)
            r=save_model(p,camera)
            self.assertIsNone(r["orientation"])
            self.assertEqual(json.loads(p.read_text()),r)
            with self.assertRaises(FileExistsError):save_model(p,camera)
            with self.assertRaises(ValueError):make_model(dict(cx=1,cy=1))
            with self.assertRaises(ValueError):make_model(dict(camera,cx=-1))
            with self.assertRaises(ValueError):make_model(dict(camera,focal_px=0))
