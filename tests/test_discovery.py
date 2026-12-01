import unittest,tempfile,json,hashlib,math
from pathlib import Path
from importlib.util import find_spec

class ImportTests(unittest.TestCase):
    def test_hyg_conversion(self):
        from sagaastro.discovery_catalog import import_hyg
        from sagaastro.catalog import load_catalog
        from sagaastro.sky_labels import load_labels
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);h=p/"hyg.csv";h.write_text("id,hip,ra,dec,mag,proper,bf\n"+"\n".join(f"{i},{i+1},{i},20,2,Star{i}," for i in range(10))+"\n")
            w=p/"western.json";w.write_text(json.dumps(dict(constellations=[dict(id="CON western Fixture",common_name=dict(english="Fixture"),lines=[[1,2,3]])])))
            r=import_hyg(h,p/"out",western=w,max_stars=8)
            cat=load_catalog(p/"out/stars.csv",p/"out/manifest.json")
            labels=load_labels(p/"out/labels.json",cat)
            self.assertEqual(r["stars"],8);self.assertEqual(len(labels["segments"]),2)
            self.assertEqual(next(x.ra_deg for x in cat.stars if x.id=="HIP 2"),15)
            self.assertEqual(r["source_sha256"],hashlib.sha256(h.read_bytes()).hexdigest())

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","sgp4","numpy","cv2","PIL","scipy")),"discovery dependencies absent")
class DiscoveryTests(unittest.TestCase):
    def test_rough_window_selective_overlay(self):
        import numpy as np
        from datetime import timedelta
        from sagaastro.discovery import discover_photo,render_selection
        from sagaastro.catalog import load_catalog
        from sagaastro.sky_labels import load_labels
        from sagaastro.astronomy import _utc
        from test_target_search import fixture,L1,L2
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);config,_=fixture(p,"SATELLITE");cfg=json.loads(config.read_text())
            l=p/"labels.json";obj=json.loads(l.read_text());obj["segments"]=[dict(name="Fixture Pattern",a="0",b="1"),dict(name="Fixture Pattern",a="1",b="2")];l.write_text(json.dumps(obj))
            cat=load_catalog(p/"stars.csv",p/"manifest.json");labels=load_labels(l,cat)
            utc=_utc(cfg["photos"][0]["utc_mid"])
            fov=math.degrees(2*math.atan(300/400))
            image,r=discover_photo(p/"input-0.png",cat,labels,**cfg["site"],start_utc=(utc-timedelta(seconds=5)).isoformat(),
                end_utc=(utc+timedelta(seconds=5)).isoformat(),horizontal_fov=fov,
                satellites=[dict(name="ISS fixture",line1=L1,line2=L2,source="Historical fixture")])
            self.assertEqual(r["status"],"CANDIDATE_LIST_AVAILABLE",r)
            pattern=next(x for x in r["items"] if x["kind"]=="CONSTELLATION")
            self.assertEqual(pattern["status"],"PATTERN_CANDIDATE")
            self.assertEqual(len(pattern["segments"]),2)
            self.assertTrue(any(x["kind"]=="SATELLITE" and x["status"] in ("SAMPLED_POINT_COINCIDENCE","SAMPLED_PREDICTION_ONLY","AMBIGUOUS_MOVING_ASSOCIATION") for x in r["items"]))
            blank=render_selection(image,r,[])
            selected=render_selection(image,r,[pattern["key"]])
            self.assertFalse(np.array_equal(blank,selected))
            self.assertTrue(np.array_equal(blank,render_selection(image,r,[])))
            with self.assertRaises(ValueError):render_selection(image,r,["absent"])
    def test_focal_hypotheses(self):
        from sagaastro.discovery import camera_hypotheses
        self.assertEqual(len(camera_hypotheses(300,200,{})),9)
        self.assertEqual(len(camera_hypotheses(300,200,{"focal_length_35mm":35})),3)

    def test_no_fov_required(self):
        from sagaastro.discovery import discover_photo
        from sagaastro.catalog import load_catalog
        from test_target_search import fixture
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);config,_=fixture(p,"SATELLITE");cfg=json.loads(config.read_text())
            cat=load_catalog(p/"stars.csv",p/"manifest.json");utc=cfg["photos"][0]["utc_mid"]
            _,r=discover_photo(p/"input-0.png",cat,None,**cfg["site"],start_utc=utc,end_utc=utc)
            self.assertEqual(r["status"],"CANDIDATE_LIST_AVAILABLE",r)
            self.assertLess(abs(r["model"]["camera"]["focal_px"]-200),2)
            self.assertEqual(r["model"]["basis"],"CONTINUOUS_PINHOLE_FOCAL_PROPOSAL")

    def test_satellite_short_window_and_explicit_trail(self):
        from sagaastro.discovery import discover_photo,satellite_sample_times
        from sagaastro.catalog import load_catalog
        from sagaastro.astronomy import _utc
        from datetime import timedelta
        from test_target_search import fixture,L1,L2
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);config,_=fixture(p,"SATELLITE");cfg=json.loads(config.read_text())
            cat=load_catalog(p/"stars.csv",p/"manifest.json");utc=_utc(cfg["photos"][1]["utc_mid"])
            times,scope=satellite_sample_times(utc,utc+timedelta(seconds=120),16)
            self.assertEqual(len(times),32);self.assertEqual(times[0],utc);self.assertEqual(times[-1],utc+timedelta(seconds=120))
            self.assertEqual(scope,"BOUNDED_SHORT_WINDOW_SAMPLES_NOT_CONTINUOUS")
            self.assertEqual(satellite_sample_times(utc,utc+timedelta(days=1),1)[1],"COARSE_NOT_PASS_SEARCH")
            sat=[dict(name="ISS fixture",line1=L1,line2=L2,source="fixture")]
            fov=math.degrees(2*math.atan(300/400))
            _,r=discover_photo(p/"input-1.png",cat,None,**cfg["site"],start_utc=utc,end_utc=utc,horizontal_fov=fov,satellites=sat,exposure_s=15)
            item=next(x for x in r["items"] if x["kind"]=="SATELLITE")
            self.assertEqual(item["status"],"GEOMETRIC_LINE_CANDIDATE",item)
            self.assertEqual(len(item["detected_segments"]),1)
            _,r=discover_photo(p/"input-0.png",cat,None,**cfg["site"],start_utc=utc-timedelta(seconds=10),end_utc=utc,horizontal_fov=fov,satellites=sat)
            self.assertEqual(len(r["satellite_sample_utc"]),11)
            self.assertEqual(r["satellite_max_sample_gap_s"],1.)
            self.assertEqual(len(next(x for x in r["items"] if x["kind"]=="SATELLITE")["samples"]),11)
