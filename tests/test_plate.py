import unittest
from importlib.util import find_spec
from sagaastro.plate import diagnose,context_status,digest_json
from sagaastro.optics import Orientation,enu_to_horizontal
from sagaastro.distortion import DistortedCamera
from sagaastro.config import defaults

class ContextTests(unittest.TestCase):
    def test_revision_and_hash(self):
        s=dict(profile_id="test",revision=1,config=defaults())
        r=dict(context=dict(profile_id="test",profile_revision=1,config_sha256=digest_json(s["config"]),
                            camera_generation=None,image_sha256="image"))
        self.assertEqual(context_status(r,s,source_sha256="image")["status"],"CONTEXT_MATCH_DIAGNOSTIC_ONLY")
        s["revision"]=2
        self.assertEqual(context_status(r,s,source_sha256="image")["differences"],["profile_revision"])
        self.assertEqual(context_status(r,s)["calibration_state"],"NOT_ESTABLISHED")

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class PlateTests(unittest.TestCase):
    def test_synthetic_image_to_diagnostic(self):
        import numpy as np
        camera=DistortedCamera(180,100,100)
        orientation=Orientation(120,40,10)
        y,x=np.indices((200,200))
        image=np.full((200,200),5.,dtype=float)
        predictions=[]
        for i,(px,py) in enumerate([(25,30),(75,45),(140,25),(170,65),(25,115),(85,110),(150,130),(70,175),(155,175)]):
            image+=180*np.exp(-((x-px)**2+(y-py)**2)/4)
            h=enu_to_horizontal(orientation.camera_to_enu(camera.pixel_to_ray(px,py)))
            predictions.append(dict(id=str(i),azimuth_deg=h["azimuth_deg"],altitude_deg=h["altitude_deg"]))
        r=diagnose(image.astype(np.uint8),camera,orientation,predictions)
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
        self.assertEqual(len(r["association"]["matches"]),9)
        self.assertFalse(set(r["training_ids"])&set(r["holdout_ids"]))
        self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
    def test_empty_no_solution(self):
        import numpy as np
        r=diagnose(np.zeros((100,100),dtype=np.uint8),DistortedCamera(100,50,50),Orientation(0,0),[])
        self.assertEqual(r["diagnostic"],"INSUFFICIENT_ASSOCIATIONS")
