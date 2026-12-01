import unittest,tempfile,json,hashlib
from pathlib import Path
from datetime import timedelta,timezone
from importlib.util import find_spec

L1="1 25544U 98067A   19343.69339541  .00001764  00000-0  38792-4 0  9991"
L2="2 25544  51.6439 211.2001 0007417  17.6667  85.6398 15.50103472202482"

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","sgp4","numpy")),"satellite dependencies absent")
class SatelliteTests(unittest.TestCase):
    def test_documented_orbit_and_age(self):
        from astropy.time import Time
        from sagaastro.satellite import load_tle,satellite_direction
        sat,_=load_tle(L1,L2)
        t=Time(2458827.362605,format="jd",scale="utc").to_datetime(timezone=timezone.utc)
        # Reference geodetic subpoint and height from Astropy documentation:
        # https://docs.astropy.org/en/stable/coordinates/satellites.html
        r=satellite_direction(sat,t,-24.6609379,160.34199789,0)
        self.assertEqual(r["status"],"PREDICTED")
        self.assertGreater(r["altitude_deg"],89.99)
        self.assertAlmostEqual(r["range_km"],420.17927591,places=2)
        self.assertEqual(satellite_direction(sat,t+timedelta(days=20),-25,159,0)["status"],"TLE_AGE_LIMIT")
        with self.assertRaises(ValueError):load_tle(L1[:-1]+str((int(L1[-1])+1)%10),L2)

def fixture(root,kind):
    import numpy as np,cv2
    from PIL import Image
    from astropy.time import Time
    from sagaastro.satellite import load_tle,satellite_direction
    from sagaastro.astronomy import horizontal_to_icrs
    from sagaastro.optics import Orientation,enu_to_horizontal,horizontal_to_enu
    from sagaastro.distortion import DistortedCamera
    from sagaastro.catalog import load_catalog,predict
    from sagaastro.ephemeris import solar_system
    t=Time(2458827.362605,format="jd",scale="utc").to_datetime(timezone=timezone.utc)
    site=(-25.,159.,0.)
    sat,_=load_tle(L1,L2)
    if kind=="SATELLITE":
        target=dict(kind=kind,name="Historical ISS TLE fixture",line1=L1,line2=L2,source="Astropy documentation example")
        def direction(utc):return satellite_direction(sat,utc,*site)
        exposures=(.01,15.)
    else:
        solar=solar_system(t,*site,bodies=("moon","mercury","venus","mars","jupiter","saturn","uranus","neptune"))
        body=max(solar["bodies"],key=lambda r:r["altitude_deg"])
        assert body["altitude_deg"]>15,body
        target=dict(kind="BODY",id=body["name"])
        def direction(utc):return solar_system(utc,*site,bodies=(body["name"],))["bodies"][0]
        exposures=(.01,.01)
    d=direction(t);cam=DistortedCamera(200,150,150);ori=Orientation(d["azimuth_deg"],d["altitude_deg"])
    model=root/"model.json"
    model.write_text(json.dumps(dict(camera=dict(focal_px=200,cx=150,cy=150),orientation=dict(azimuth_deg=d["azimuth_deg"],altitude_deg=d["altitude_deg"]))))
    coords=[(40,45),(105,40),(220,45),(260,95),(40,150),(250,160),(45,240),(115,260),(235,245),(80,90)]
    csvrows=["id,ra_deg,dec_deg,magnitude"]
    for i,(x,y) in enumerate(coords):
        h=enu_to_horizontal(ori.camera_to_enu(cam.pixel_to_ray(x,y)))
        r=horizontal_to_icrs(h["azimuth_deg"],h["altitude_deg"],t,*site)
        csvrows.append(f'{i},{r["ra_deg"]},{r["dec_deg"]},2')
    data=("\n".join(csvrows)+"\n").encode();digest=hashlib.sha256(data).hexdigest()
    cp=root/"stars.csv";mp=root/"manifest.json";cp.write_bytes(data)
    mp.write_text(json.dumps(dict(name="synthetic reference",version="1",source_url="fixture",license="fixture",frame="ICRS",epoch="J2000.0",sha256=digest)))
    (root/"labels.json").write_text(json.dumps(dict(format_version=1,catalog_sha256=digest,source="fixture",license="fixture",names={"9":"Fixture Target"},segments=[])))
    cat=load_catalog(cp,mp)
    def pixel(d):return cam.ray_to_pixel(ori.enu_to_camera(horizontal_to_enu(d["azimuth_deg"],d["altitude_deg"])))
    photos=[];expected=[]
    y,x=np.indices((300,300))
    for i,exp in enumerate(exposures):
        utc=t+timedelta(seconds=10*i)
        img=np.full((300,300),5.,dtype=float)
        for s in predict(cat,utc,*site)["stars"]:
            px,py=pixel(s)
            img+=180*np.exp(-((x-px)**2+(y-py)**2)/4)
        px,py=pixel(direction(utc))
        expected.append([px,py])
        if kind=="SATELLITE" and i==1:
            a,b=[pixel(direction(utc+timedelta(seconds=exp*f))) for f in (-.5,.5)]
            assert np.linalg.norm(np.subtract(a,b))>15,(a,b)
            img=np.rint(img).astype(np.uint8)
            cv2.line(img,tuple(map(round,a)),tuple(map(round,b)),210,2)
        else:img+=180*np.exp(-((x-px)**2+(y-py)**2)/4)
        name=f"input-{i}.png";Image.fromarray(np.clip(img,0,250).astype(np.uint8)).save(root/name)
        photos.append(dict(file=name,model="model.json",utc_mid=utc.isoformat(),exposure_s=exp,black=None,white=None))
    config=dict(format_version=1,site=dict(latitude_deg=site[0],longitude_deg=site[1],height_m=site[2]),
        catalog="stars.csv",manifest="manifest.json",labels="labels.json",gaia=False,allow_prediction=False,gate_px=5,
        targets=[dict(kind="STAR",id="Fixture Target"),target],photos=photos)
    p=root/"search.json";p.write_text(json.dumps(config))
    return p,expected

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","sgp4","numpy","cv2","PIL")),"target search dependencies absent")
class TargetSearchTests(unittest.TestCase):
    def test_satellite_and_star_across_photos(self):
        from sagaastro.target_search import search,verify_search
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,expected=fixture(root,"SATELLITE");out=root/"out"
            r=search(p,out)
            self.assertEqual([s["candidate_count"] for s in r["target_summary"]],[2,2],r["target_summary"])
            self.assertEqual([f["targets"][1]["candidate"]["kind"] for f in r["photos"]],["POINT","LINE"])
            for f,xy in zip(r["photos"],expected):
                self.assertEqual(f["reference_target_stars_excluded"],["9"])
                self.assertLess(max(abs(a-b) for a,b in zip(f["targets"][1]["prediction"]["pixel_xy"],xy)),.5)
            self.assertEqual(verify_search(p,out)["status"],"CONSISTENT")
            (out/"photo-001.png").write_bytes(b"bad")
            self.assertEqual(verify_search(p,out)["status"],"INCONSISTENT")
    def test_body_and_duplicate_or_missing_time(self):
        from sagaastro.target_search import search
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,_=fixture(root,"BODY");r=search(p,root/"out")
            self.assertEqual([s["candidate_count"] for s in r["target_summary"]],[2,2],r["target_summary"])
            obj=json.loads(p.read_text());obj["photos"][1]["utc_mid"]=None;p.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):search(p,root/"missing")
            obj["photos"][1]["utc_mid"]="2019-12-10T23:00:00Z"
            obj["photos"][1]["file"]=obj["photos"][0]["file"];p.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):search(p,root/"duplicate")

    def test_orientation_free_satellite_search(self):
        from sagaastro.target_search import search,verify_search
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,expected=fixture(root,"SATELLITE")
            model=root/"model.json";m=json.loads(model.read_text());m["orientation"]=None;model.write_text(json.dumps(m))
            r=search(p,root/"automatic")
            self.assertEqual([s["candidate_count"] for s in r["target_summary"]],[2,2],r)
            for f,xy in zip(r["photos"],expected):
                a=f["attitude_search"]
                self.assertEqual(f["alignment"],"WITHHELD_RESIDUAL_GATE_PASS",a)
                self.assertEqual(f["alignment_method"],"ORIENTATION_FREE_KNOWN_INTRINSICS_V1")
                self.assertTrue(set(a["seed_source_indices"]).isdisjoint(a["withheld_source_indices"]))
                self.assertTrue({m["catalog_id"] for m in a["training_matches"]}.isdisjoint({m["catalog_id"] for m in a["withheld_matches"]}))
                self.assertGreaterEqual(len(a["withheld_matches"]),2)
                self.assertNotIn("9",{m["catalog_id"] for m in a["training_matches"]+a["withheld_matches"]})
                self.assertLess(max(abs(a-b) for a,b in zip(f["targets"][1]["prediction"]["pixel_xy"],xy)),.5)
            self.assertEqual(verify_search(p,root/"automatic")["status"],"CONSISTENT")
    def test_orientation_free_insufficient_sources(self):
        import numpy as np
        from PIL import Image
        from sagaastro.target_search import search
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,_=fixture(root,"SATELLITE")
            model=root/"model.json";m=json.loads(model.read_text());m["orientation"]=None;model.write_text(json.dumps(m))
            Image.fromarray(np.zeros((300,300),np.uint8)).save(root/"input-0.png")
            r=search(p,root/"unresolved")
            first=r["photos"][0]
            self.assertEqual(first["alignment"],"INSUFFICIENT_SOLVER_SOURCES")
            self.assertTrue(all(x["candidate"] is None and x["prediction"]["pixel_xy"] is None for x in first["targets"]))

    def test_rotated_second_photo_orientation_free(self):
        import numpy as np
        from PIL import Image
        from sagaastro.target_search import search
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p,expected=fixture(root,"SATELLITE")
            model=root/"model.json";m=json.loads(model.read_text());m["orientation"]=None
            model.write_text(json.dumps(m))
            m["camera"]["cy"]=149
            (root/"rotated-model.json").write_text(json.dumps(m))
            with Image.open(root/"input-1.png") as im:rot=np.rot90(np.asarray(im)).copy()
            Image.fromarray(rot).save(root/"rotated.png")
            cfg=json.loads(p.read_text());cfg["photos"][1].update(file="rotated.png",model="rotated-model.json");p.write_text(json.dumps(cfg))
            r=search(p,root/"rotated-out")
            self.assertEqual([s["candidate_count"] for s in r["target_summary"]],[2,2],r["target_summary"])
            actual=r["photos"][1]["targets"][1]["prediction"]["pixel_xy"]
            want=[expected[1][1],299-expected[1][0]]
            self.assertLess(max(abs(a-b) for a,b in zip(actual,want)),.5)
            rotations=[np.asarray(f["alignment_solution"]["rotation_camera_to_enu"]) for f in r["photos"]]
            self.assertGreater(np.linalg.norm(rotations[0]-rotations[1]),1.)
