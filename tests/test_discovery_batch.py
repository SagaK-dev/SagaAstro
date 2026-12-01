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


class SeriesPolicyTests(unittest.TestCase):
    def report(self,name,fov=60.,status="CANDIDATE_LIST_AVAILABLE",shape=(480,640),holdout=3,k1=0.):
        h,w=shape
        return dict(source_sha256=name,status=status,image_shape=[h,w],
            model=dict(camera=dict(projection="pinhole",focal_px=w/(2*math.tan(math.radians(fov)/2)),
                cx=(w-1)/2,cy=(h-1)/2,k1=k1),basis="CALLER_HORIZONTAL_FOV"),
            alignment=dict(diagnostic="WITHHELD_RESIDUAL_GATE_PASS",training=dict(count=6),holdout=dict(count=holdout)),
            trials=[dict(basis="CALLER_HORIZONTAL_FOV",status="WITHHELD_RESIDUAL_GATE_PASS")],items=[])

    def run_series(self,rows,retries,opts=None):
        from unittest.mock import patch
        from sagaastro.discovery_series import discover_series
        options=opts or [{} for _ in rows]
        calls=[]
        def solve(path,cat,labels,**kw):
            calls.append((path,kw.copy()))
            if len(calls)<=len(rows):return None,rows[path]
            return None,retries[(path,kw["horizontal_fov"])]
        with patch("sagaastro.discovery_series.discover_photo",side_effect=solve):
            out=discover_series(list(enumerate(options)),None,None)
        return [r for _,r in out],calls

    def test_cross_photo_scale_proposal_revalidates_and_no_chain(self):
        donor=self.report("a")
        missing=self.report("b",status="NO_FOCAL_CONSENSUS")
        another=self.report("c",status="NO_FOCAL_CONSENSUS")
        out,calls=self.run_series([donor,missing,another],{(1,60.):self.report("b"),(2,60.):self.report("c")},
            [{},{"start_utc":"target-b"},{"start_utc":"target-c"}])
        self.assertEqual(len(calls),5)
        self.assertEqual(calls[3][1],dict(start_utc="target-b",horizontal_fov=60.))
        for r in out[1:]:
            self.assertEqual(r["model"]["basis"],"CROSS_PHOTO_FOV_PROPOSAL")
            self.assertEqual(r["series_recovery"]["status"],"UNIQUE_SUPPORTED_SCALE")
            self.assertEqual([d["photo"] for d in r["series_recovery"]["trials"][0]["donors"]],[1])

    def test_two_scales_and_incomplete_rival_abstain(self):
        a,b=self.report("a",60.),self.report("b",70.)
        missing=self.report("c",status="NO_FOCAL_CONSENSUS")
        passed=self.report("c")
        unresolved=self.report("c",status="ALIGNMENT_UNRESOLVED")
        unresolved["trials"]=[dict(status="SEARCH_LIMIT")]
        rejected=dict(unresolved,trials=[dict(status="NO_CONSENSUS")])
        for other,want in ((passed,"COMPETING_SUPPORTED_SCALES"),(unresolved,"DONOR_EVALUATION_UNRESOLVED"),(rejected,"UNIQUE_SUPPORTED_SCALE")):
            with self.subTest(want=want):
                out,calls=self.run_series([a,b,missing],{(2,60.):passed,(2,70.):other})
                self.assertEqual(len(calls),5)
                self.assertEqual(out[2]["series_recovery"]["status"],want)
                self.assertEqual(out[2]["status"],"CANDIDATE_LIST_AVAILABLE" if want=="UNIQUE_SUPPORTED_SCALE" else "NO_FOCAL_CONSENSUS")

    def test_donor_restrictions_and_limits(self):
        missing=self.report("z",status="NO_FOCAL_CONSENSUS")
        for donors in ([self.report("a",holdout=2)],[self.report("a",shape=(480,600))],
                       [self.report("a",k1=.02)]):
            out,calls=self.run_series(donors+[missing],{})
            self.assertEqual(out[-1]["series_recovery"]["status"],"NO_COMPATIBLE_DONOR")
            self.assertEqual(len(calls),2)
        out,calls=self.run_series([self.report(str(i),fov) for i,fov in enumerate((30.,40.,50.,60.))]+[missing],{})
        self.assertEqual(out[-1]["series_recovery"]["status"],"DONOR_SCALE_LIMIT")
        self.assertEqual(len(calls),5)
        out,calls=self.run_series([self.report("a"),missing],{},[{},dict(horizontal_fov=60.)])
        self.assertNotIn("series_recovery",out[-1]);self.assertEqual(len(calls),2)
        out,calls=self.run_series([self.report("a"),dict(missing,status="AMBIGUOUS_FOCAL_HYPOTHESES")],{})
        self.assertNotIn("series_recovery",out[-1]);self.assertEqual(len(calls),2)

    def test_source_change_and_duplicate_rejected(self):
        missing=self.report("b",status="NO_FOCAL_CONSENSUS")
        with self.assertRaisesRegex(ValueError,"changed"):
            self.run_series([self.report("a"),missing],{(1,60.):self.report("changed")})
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.run_series([self.report("a"),self.report("a")],{})
