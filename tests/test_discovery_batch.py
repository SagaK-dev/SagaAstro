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
            # A JSON boolean equals integer 1 in Python, but it is not the
            # same report field or producer output.
            report_path=out/"search-report.json"
            original=report_path.read_bytes()
            for altered in (dict(r,format_version=True),dict(r,format_version=1.0)):
                report_path.write_text(json.dumps(altered))
                self.assertEqual(verify_batch(cfg,out)["status"],"INCONSISTENT")
            report_path.write_bytes(original)

            # Existing exact point+trail fixture cannot establish a point-only
            # sequence; the optional report is covered by full reproduction.
            obj["satellite_sequence"]=dict(adjacent_gap_s=[[9,11]])
            cfg.write_text(json.dumps(obj));seq=p/"sequence"
            sr=run_batch(cfg,seq)
            self.assertEqual(sr["satellite_sequence"]["status"],"NO_COMPLETE_SAMPLED_SEQUENCE")
            self.assertEqual(verify_batch(cfg,seq)["status"],"CONSISTENT")
            altered=json.loads((seq/"search-report.json").read_text())
            altered["satellite_sequence"]["status"]="UNIQUE_SAMPLED_SEQUENCE_CANDIDATE"
            (seq/"search-report.json").write_text(json.dumps(altered))
            self.assertEqual(verify_batch(cfg,seq)["status"],"INCONSISTENT")
            obj.pop("satellite_sequence");cfg.write_text(json.dumps(obj))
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
        self.assertEqual(calls[3][1],dict(start_utc="target-b",horizontal_fov=60.,_allow_tight_satellite=False))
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


@unittest.skipUnless(all(find_spec(x) for x in ("astropy","sgp4","numpy","cv2","PIL","scipy")),"discovery dependencies absent")
class SeriesIntegrationTests(unittest.TestCase):
    def test_real_solver_recovers_after_injected_focal_proposal_failure(self):
        """Controlled fault injection, not a naturally missed or independent image."""
        import numpy as np,hashlib
        from PIL import Image
        from unittest.mock import patch
        from sagaastro.astronomy import horizontal_to_icrs
        from sagaastro.optics import Orientation,enu_to_horizontal,horizontal_to_enu
        from sagaastro.distortion import DistortedCamera
        from sagaastro.catalog import load_catalog,predict
        from sagaastro.discovery_series import discover_series
        utc="2019-12-10T12:00:00Z";site=dict(latitude_deg=35.,longitude_deg=138.,height_m=0.)
        w,h=640,480;focal=600.;fov=math.degrees(2*math.atan(w/(2*focal)))
        camera=DistortedCamera(focal,(w-1)/2,(h-1)/2)
        ori=Orientation(140,60,0)
        points=[(83,69),(190,83),(306,62),(453,88),(553,123),(89,187),
                (218,173),(379,147),(511,219),(124,303),(242,262),(350,327),
                (477,339),(563,389),(188,398),(326,407)]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);rows=["id,ra_deg,dec_deg,magnitude"]
            for i,(x,y) in enumerate(points):
                a=enu_to_horizontal(ori.camera_to_enu(camera.pixel_to_ray(x,y)))
                r=horizontal_to_icrs(a["azimuth_deg"],a["altitude_deg"],utc,**site)
                rows.append(f'{i},{r["ra_deg"]},{r["dec_deg"]},{2+i*.01}')
            data=("\n".join(rows)+"\n").encode();digest=hashlib.sha256(data).hexdigest()
            (root/"stars.csv").write_bytes(data)
            (root/"manifest.json").write_text(json.dumps(dict(name="series synthetic fixture",version="1",
                source_url="fixture",license="fixture",frame="ICRS",epoch="J2000.0",sha256=digest)))
            cat=load_catalog(root/"stars.csv",root/"manifest.json")
            refs=predict(cat,utc,**site)["stars"];yy,xx=np.indices((h,w))
            truth={}
            for frame,roll in enumerate((0,8)):
                pose=Orientation(140,60,roll);img=np.full((h,w),5.+frame)
                for ref in refs:
                    x,y=camera.ray_to_pixel(pose.enu_to_camera(horizontal_to_enu(ref["azimuth_deg"],ref["altitude_deg"])))
                    self.assertTrue(5<x<w-5 and 5<y<h-5)
                    if frame:truth["STAR:"+ref["id"]]=(x,y)
                    img+=(205-int(ref["id"])*5)*np.exp(-((xx-x)**2+(yy-y)**2)/4)
                Image.fromarray(np.clip(np.rint(img),0,250).astype(np.uint8)).save(root/f"frame{frame}.png")
            options=dict(start_utc=utc,end_utc=utc)
            with patch("sagaastro.focal_search.proposal_camera",return_value=(None,dict(status="NO_FOCAL_CONSENSUS"))):
                result=discover_series([(root/"frame0.png",dict(options,horizontal_fov=fov)),
                    (root/"frame1.png",dict(options,horizontal_fov=None))],cat,None,**site)
            donor,target=[r for _,r in result]
            self.assertEqual(donor["status"],"CANDIDATE_LIST_AVAILABLE",donor)
            self.assertEqual(target["status"],"CANDIDATE_LIST_AVAILABLE",target)
            self.assertEqual(target["series_recovery"]["status"],"UNIQUE_SUPPORTED_SCALE")
            self.assertEqual(target["series_recovery"]["initial_status"],"NO_FOCAL_CONSENSUS")
            found={x["key"]:x["detected_points"][0] for x in target["items"] if x["kind"]=="STAR" and x["status"]=="GEOMETRIC_POINT_CANDIDATE"}
            self.assertGreaterEqual(len(found),12)
            self.assertTrue(set(found)<=set(truth))
            self.assertTrue(all(math.dist(x,truth[k])<2 for k,x in found.items()))
