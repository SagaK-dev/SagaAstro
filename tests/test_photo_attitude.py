import unittest
from importlib.util import find_spec

@unittest.skipUnless(all(find_spec(x) for x in ("numpy","scipy","cv2")),"solver dependencies absent")
class AttitudeTests(unittest.TestCase):
    def fixture(self):
        import numpy as np
        from sagaastro.distortion import DistortedCamera
        from sagaastro.optics import Orientation,enu_to_horizontal
        camera=DistortedCamera(240,180,140)
        orientation=Orientation(30,45,13)
        xy=[(42,35),(111,42),(229,32),(303,51),(70,125),(165,100),(270,136),(47,218),(145,242),(252,224),(308,235),(202,190)]
        yy,xx=np.indices((280,360))
        image=np.full((280,360),5.,float);refs=[]
        for i,(x,y) in enumerate(xy):
            image+=(180-i*3)*np.exp(-((xx-x)**2+(yy-y)**2)/4)
            h=enu_to_horizontal(orientation.camera_to_enu(camera.pixel_to_ray(x,y)))
            refs.append(dict(id=f"s{i}",azimuth_deg=h["azimuth_deg"],altitude_deg=h["altitude_deg"]))
        return image.astype(np.uint8),camera,orientation,refs
    def test_distinct_catalog_patterns_abstain(self):
        from sagaastro.photo_attitude import solve_photo_attitude
        image,camera,_,refs=self.fixture()
        # A rigid azimuth rotation preserves the angular pattern and produces a
        # competing, physically distinct above-horizon attitude.
        duplicate=[dict(r,id="copy-"+r["id"],azimuth_deg=(r["azimuth_deg"]+135)%360) for r in refs]
        r=solve_photo_attitude(image,camera,refs+duplicate)
        self.assertEqual(r["diagnostic"],"AMBIGUOUS_HYPOTHESES",r["seed"])
        self.assertIsNone(r["solution"])
    def test_distractors_and_withheld_sources(self):
        import numpy as np
        from sagaastro.photo_attitude import solve_photo_attitude
        image,camera,orientation,refs=self.fixture()
        rng=np.random.default_rng(42)
        # Add a sparse deterministic background catalog outside the camera FOV.
        # It is not a real catalog or completeness test.
        for i in range(150):
            az=float(rng.uniform(140,280));alt=float(rng.uniform(3,65))
            refs.append(dict(id=f"d{i}",azimuth_deg=az,altitude_deg=alt))
        r=solve_photo_attitude(image,camera,refs)
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS",r)
        actual=np.asarray(r["solution"]["rotation_camera_to_enu"])
        expected=np.asarray(orientation.basis()).T
        self.assertLess(np.linalg.norm(actual-expected),.003)
        self.assertTrue(set(r["seed_source_indices"]).isdisjoint(r["withheld_source_indices"]))
        self.assertGreaterEqual(len(r["withheld_matches"]),2)
    def test_wrong_intrinsics_abstain(self):
        from sagaastro.photo_attitude import solve_photo_attitude
        from sagaastro.distortion import DistortedCamera
        image,_,_,refs=self.fixture()
        r=solve_photo_attitude(image,DistortedCamera(80,180,140),refs)
        self.assertNotEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
