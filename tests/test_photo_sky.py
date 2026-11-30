import unittest,tempfile,json,hashlib
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo import analyze_photo,verify_photo
from sagaastro.config import defaults
from sagaastro.distortion import DistortedCamera
from sagaastro.optics import Orientation,enu_to_horizontal

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy","astropy")),"photo astronomy dependencies absent")
class PhotoSkyTests(unittest.TestCase):
    def test_same_raster_sky_diagnostic(self):
        from sagaastro.astronomy import horizontal_to_icrs
        import numpy as np
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);utc="2020-01-01T00:00:00Z"
            cfg=defaults();cfg["site"].update(latitude_deg=35.,longitude_deg=138.,elevation_m=0.)
            snap=dict(profile_id="fixture",revision=1,config=cfg)
            c=DistortedCamera(180,100,100);o=Orientation(120,40,10)
            y,x=np.indices((200,200));image=np.full((200,200),5.,dtype=float)
            rows=["id,ra_deg,dec_deg,magnitude"]
            for i,(px,py) in enumerate([(25,30),(75,45),(140,25),(170,65),(25,115),(85,110),(150,130),(70,175),(155,175)]):
                image+=180*np.exp(-((x-px)**2+(y-py)**2)/4)
                h=enu_to_horizontal(o.camera_to_enu(c.pixel_to_ray(px,py)))
                q=horizontal_to_icrs(h["azimuth_deg"],h["altitude_deg"],utc,35,138,0)
                rows.append(f'{i},{q["ra_deg"]},{q["dec_deg"]},2')
            p=root/"sky.png";Image.fromarray(image.astype(np.uint8)).save(p)
            csv=root/"stars.csv";data=("\n".join(rows)+"\n").encode();csv.write_bytes(data)
            manifest=root/"manifest.json";manifest.write_text(json.dumps(dict(name="synthetic",version="1",source_url="fixture",license="fixture",frame="ICRS",epoch="J2000.0",sha256=hashlib.sha256(data).hexdigest())))
            model=root/"model.json";model.write_text(json.dumps(dict(camera=dict(focal_px=180,cx=100,cy=100),orientation=dict(azimuth_deg=120,altitude_deg=40,roll_deg=10))))
            opts=dict(utc=utc,snapshot=snap,catalog_path=csv,manifest_path=manifest,model_path=model)
            labels=root/"labels.json";labels.write_text(json.dumps(dict(format_version=1,catalog_sha256=hashlib.sha256(data).hexdigest(),source="synthetic",license="fixture",names={"0":"Fixture A","1":"Fixture B"},segments=[dict(name="Fixture",a="0",b="1")])))
            r=analyze_photo(p,root/"out",**opts,labels_path=labels,bodies=("moon","mars"))
            self.assertEqual(r["astronomy"]["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
            self.assertEqual(r["astronomy"]["context"]["image_sha256"],r["source"]["sha256"])
            self.assertEqual(len(r["astronomy"]["association"]["matches"]),9)
            self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
            self.assertEqual(verify_photo(root/"out",p)["status"],"CONSISTENT")
            named=r["astronomy"]["named_predictions"]
            self.assertEqual(named["model_basis"],"FITTED_MODEL_NOT_CALIBRATED")
            self.assertEqual(named["stars"][0]["name"],"Fixture A")
            self.assertEqual(named["constellation_segments"][0]["status"],"PREDICTED_RASTER_CHORD")
            self.assertEqual([b["id"] for b in named["solar_system"]],["moon","mars"])
            self.assertTrue(all(b["identification"]=="NOT_ESTABLISHED" for b in named["solar_system"]))
            self.assertGreaterEqual(sum(s["association_candidate"] is not None for s in named["stars"]),8)
            self.assertEqual(r["named_overlay"]["file"],"named-overlay.png")
            self.assertEqual(verify_photo(root/"out",p)["status"],"CONSISTENT")
            (root/"out/named-overlay.png").write_bytes(b"bad")
            self.assertEqual(verify_photo(root/"out",p)["status"],"INCONSISTENT")
            cfg["camera"]["width_px"]=201
            with self.assertRaises(ValueError):analyze_photo(p,root/"wrong",**opts)
