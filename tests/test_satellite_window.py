import unittest
from datetime import datetime,timedelta,timezone
from importlib.util import find_spec
from sagaastro.satellite_window import grid,refinement_times,COARSE_TOTAL,REFINE_TOTAL
T=datetime(2019,12,9,20,42,tzinfo=timezone.utc)

class GridPolicyTests(unittest.TestCase):
    def test_coarse_grid_limits_endpoints(self):
        for duration in (121,1800,7200,14400):
            for count in (1,2,16):
                end=T+timedelta(seconds=duration);times=grid(T,end,count)
                self.assertEqual(times[0],T);self.assertEqual(times[-1],end)
                self.assertLessEqual(len(times)*count,COARSE_TOTAL)
                self.assertEqual(sorted(set(times)),times)
        for seconds in (120,14401):
            with self.assertRaises(ValueError):grid(T,T+timedelta(seconds=seconds),1)

    def test_refinement_is_proposal_only_and_no_gap_bridging(self):
        times=[T+timedelta(seconds=i*2) for i in range(3)]
        rows=[dict(pixel_xy=[0,0]),dict(pixel_xy=[20,0]),dict(pixel_xy=[40,0])]
        extra,audit=refinement_times(times,rows,[(10,0)],REFINE_TOTAL)
        self.assertIn(T+timedelta(seconds=1),extra)
        self.assertFalse(audit["truncated"])
        extra,audit=refinement_times(times,rows,[(10,0)],1)
        self.assertEqual(extra,[]);self.assertTrue(audit["truncated"])
        rows[1]["pixel_xy"]=None
        self.assertEqual(refinement_times(times,rows,[(10,0)],REFINE_TOTAL)[0],[])

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","sgp4","numpy")),"astronomy dependencies absent")
class GridGeometryTests(unittest.TestCase):
    def test_vector_grid_matches_scalar_reference(self):
        import numpy as np
        from astropy.time import Time
        from sagaastro.catalog import Catalog,Star,predict
        from sagaastro.satellite import load_tle,satellite_direction
        from sagaastro.distortion import DistortedCamera
        from sagaastro.optics import Orientation,horizontal_to_enu
        from sagaastro.astronomy import horizontal_to_icrs
        from sagaastro.satellite_window import evaluate_grid
        from test_target_search import L1,L2
        t=Time(2458827.362605,format="jd",scale="utc").to_datetime(timezone=timezone.utc)
        site=(-25.,159.,0.);sat,_=load_tle(L1,L2)
        sd=satellite_direction(sat,t,*site);ori=Orientation(sd["azimuth_deg"],sd["altitude_deg"])
        camera=DistortedCamera(250,199.5,199.5);rotation=np.asarray(ori.basis()).T
        stars=[]
        for i,(x,y) in enumerate(((50,60),(300,80),(70,290),(310,280),(180,50),(180,330))):
            from sagaastro.optics import enu_to_horizontal
            a=enu_to_horizontal(ori.camera_to_enu(camera.pixel_to_ray(x,y)))
            r=horizontal_to_icrs(a["azimuth_deg"],a["altitude_deg"],t,*site)
            stars.append(Star(str(i),r["ra_deg"],r["dec_deg"],2.))
        cat=Catalog(tuple(stars),{});ids=[s.id for s in stars]
        def vectors(time):
            by={r["id"]:r for r in predict(cat,time,*site)["stars"]}
            return np.asarray([horizontal_to_enu(by[k]["azimuth_deg"],by[k]["altitude_deg"]) for k in ids])
        fixed=vectors(t);times=[t+timedelta(seconds=x) for x in (-5,-.37,0,2.21,5)]
        rows,dirs,meta=evaluate_grid(times,sat,cat,ids,fixed,rotation,camera,site,400,400,None,45,False)
        self.assertEqual(meta["iers_source"],"BUNDLED_IERS_B")
        for time,row in zip(times,rows):
            u,_,vt=np.linalg.svd(vectors(time).T@fixed);d=np.eye(3);d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
            matrix=u@d@vt@rotation
            sd=satellite_direction(sat,time,*site)
            expected=camera.ray_to_pixel(matrix.T@np.asarray(horizontal_to_enu(sd["azimuth_deg"],sd["altitude_deg"])))
            self.assertEqual(row["status"],"PREDICTED")
            self.assertLess(np.linalg.norm(np.subtract(row["pixel_xy"],expected)),1e-6)
            self.assertEqual(row["iers_sha256"],sd["iers_sha256"])
        stale=[t+timedelta(days=20)]
        rows,_,_=evaluate_grid(stale,sat,cat,ids,fixed,rotation,camera,site,400,400,None,45,False)
        self.assertEqual(rows[0]["status"],"TLE_AGE_LIMIT")
        self.assertIsNone(rows[0]["pixel_xy"])
