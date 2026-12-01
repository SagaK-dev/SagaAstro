import unittest,tempfile,json,math
from pathlib import Path
from importlib.util import find_spec

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","sgp4","numpy","cv2","PIL","scipy")),"discovery dependencies absent")
class BatchTests(unittest.TestCase):
    def test_batch_reproduce_and_tamper(self):
        from sagaastro.discovery_batch import run_batch,verify_batch
        from test_target_search import fixture,L1,L2
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);cfg,_=fixture(p,"SATELLITE");old=json.loads(cfg.read_text())
            (p/"sats.json").write_text(json.dumps([dict(name="ISS fixture",line1=L1,line2=L2,source="fixture")]))
            obj=dict(format_version=1,site=old["site"],catalog=old["catalog"],manifest=old["manifest"],labels=old["labels"],satellites="sats.json",
                allow_prediction=False,photos=[dict(file=x["file"],start_utc=x["utc_mid"],end_utc=x["utc_mid"],azimuth_deg=None,
                    azimuth_tolerance_deg=45,horizontal_fov=None,exposure_s=x["exposure_s"]) for x in old["photos"]])
            cfg.write_text(json.dumps(obj));out=p/"out";r=run_batch(cfg,out)
            self.assertEqual(len(r["photos"]),2)
            sat=next(t for t in r["target_summary"] if t["kind"]=="SATELLITE")
            self.assertEqual(sat["candidate_photos"],[1,2],sat)
            self.assertEqual([x["status"] for x in sat["photo_status"]],["GEOMETRIC_POINT_CANDIDATE","GEOMETRIC_LINE_CANDIDATE"])
            self.assertEqual(verify_batch(cfg,out)["status"],"CONSISTENT")
            (out/"photo-001.png").write_bytes(b"changed")
            self.assertEqual(verify_batch(cfg,out)["status"],"INCONSISTENT")
            obj["photos"][1]["file"]=obj["photos"][0]["file"];cfg.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):run_batch(cfg,p/"duplicates")
