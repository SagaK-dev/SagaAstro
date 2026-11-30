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

    @unittest.skipUnless(find_spec("astropy"),"astropy absent")
    def test_end_to_end_local_files(self):
        import tempfile,json,hashlib,cv2,numpy as np
        from pathlib import Path
        from sagaastro.plate import run
        from sagaastro.astronomy import horizontal_to_icrs
        from sagaastro.store import Store
        from sagaastro.observe import profile_snapshot
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            cfg=defaults();cfg["site"].update(latitude_deg=35.,longitude_deg=138.,elevation_m=0.)
            store=Store(root/"profiles.sqlite3");pid=store.create("synthetic",cfg)
            snap=profile_snapshot(store.path,pid)
            c=DistortedCamera(180,100,100);o=Orientation(120,40,10)
            utc="2020-01-01T00:00:00Z"
            y,x=np.indices((200,200));image=np.full((200,200),5.,dtype=float)
            lines=["id,ra_deg,dec_deg,magnitude"]
            for i,(px,py) in enumerate([(25,30),(75,45),(140,25),(170,65),(25,115),(85,110),(150,130),(70,175),(155,175)]):
                image+=180*np.exp(-((x-px)**2+(y-py)**2)/4)
                h=enu_to_horizontal(o.camera_to_enu(c.pixel_to_ray(px,py)))
                q=horizontal_to_icrs(h["azimuth_deg"],h["altitude_deg"],utc,35,138,0)
                lines.append(f'{i},{q["ra_deg"]},{q["dec_deg"]},2')
            image_path=root/"image.png"
            self.assertTrue(cv2.imwrite(str(image_path),image.astype(np.uint8)))
            source_sha=hashlib.sha256(image_path.read_bytes()).hexdigest()
            data=("\n".join(lines)+"\n").encode()
            csv=root/"stars.csv";csv.write_bytes(data)
            manifest=root/"manifest.json"
            manifest.write_text(json.dumps(dict(name="generated",version="1",source_url="synthetic",license="fixture",frame="ICRS",epoch="J2000.0",sha256=hashlib.sha256(data).hexdigest())))
            model=root/"model.json"
            model.write_text(json.dumps(dict(camera=dict(focal_px=180,cx=100,cy=100),orientation=dict(azimuth_deg=120,altitude_deg=40,roll_deg=10))))
            output=root/"report.json";overlay=root/"overlay.png"
            report=run(image_path,output,csv,manifest,model,utc,snap,overlay=overlay)
            self.assertEqual(report["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
            self.assertEqual(report["context"]["image_sha256"],source_sha)
            self.assertTrue(overlay.is_file())
            self.assertEqual(hashlib.sha256(image_path.read_bytes()).hexdigest(),source_sha)
            self.assertEqual(json.loads(output.read_text())["calibration_state"],"NOT_ESTABLISHED")
            with self.assertRaises(FileExistsError):
                run(image_path,output,csv,manifest,model,utc,snap,overlay=overlay)
