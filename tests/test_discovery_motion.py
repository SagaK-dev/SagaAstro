import unittest
from types import SimpleNamespace as S
from sagaastro.discovery_motion import associate_moving

def row(x,y=10):return dict(utc="fixture",pixel_xy=[x,y],status="PREDICTED")
def obj(*samples):return dict(kind="SATELLITE",name="fixture",samples=list(samples))
class MotionTests(unittest.TestCase):
    def test_exact_and_window(self):
        s=[S(x=10,y=10,saturated=False)]
        for scope,status in (("EXACT_CALLER_TIME","GEOMETRIC_POINT_CANDIDATE"),("UNKNOWN_TIME_WINDOW","SAMPLED_POINT_COINCIDENCE")):
            r=associate_moving([],{"a":obj(row(10))},s,{},sample_scope=scope)[0]
            self.assertEqual(r["status"],status)
            self.assertEqual(r["time_solution"],"NOT_ESTABLISHED")
    def test_competing_star_and_objects(self):
        s=[S(x=10,y=10,saturated=False)];items=[dict(source_index=0)]
        r=associate_moving(items,{"a":obj(row(10))},s,{"star":S(x=10,y=10)},sample_scope="EXACT_CALLER_TIME")
        self.assertEqual(r[0]["status"],"AMBIGUOUS_MOVING_ASSOCIATION")
        self.assertEqual(items[0]["status"],"AMBIGUOUS_MOVING_OBJECT_OVERLAP")
        r=associate_moving([],{"a":obj(row(10)),"b":obj(row(11))},s,{},sample_scope="UNKNOWN_TIME_WINDOW")
        self.assertTrue(all(x["status"]=="AMBIGUOUS_MOVING_ASSOCIATION" for x in r))
    def test_multiple_sources_saturation_and_no_sample(self):
        s=[S(x=10,y=10,saturated=False),S(x=11,y=10,saturated=False)]
        r=associate_moving([],{"a":obj(row(10)),"b":obj(dict(utc="fixture",pixel_xy=None,status="TLE_AGE_LIMIT"))},s,{},sample_scope="EXACT_CALLER_TIME")
        self.assertEqual(r[0]["status"],"AMBIGUOUS_MOVING_ASSOCIATION")
        self.assertEqual(r[1]["status"],"NO_IN_VIEW_SAMPLE_NOT_NONDETECTION")
        s[0].saturated=s[1].saturated=True
        self.assertEqual(associate_moving([],{"a":obj(row(10))},s,{},sample_scope="EXACT_CALLER_TIME")[0]["status"],"SAMPLED_PREDICTION_ONLY")

    def test_trail_conflict_and_full_endpoint_gate(self):
        from sagaastro.discovery_motion import associate_trails
        def satellite(key):
            return dict(key=key,kind="SATELLITE",point_eligible=False,exposure_path_px=[[0,10],[5,10],[10,10],[15,10],[20,10]],status="EXPOSURE_PATH_UNRESOLVED")
        e=dict(status="LINEAR_FEATURE_CANDIDATES",truncated=False,candidates=[dict(edge_touching=False,axis_endpoints_xy=[[20,10],[0,10]])])
        a=satellite("a");associate_trails([a],e)
        self.assertEqual(a["status"],"GEOMETRIC_LINE_CANDIDATE")
        a,b=satellite("a"),satellite("b");associate_trails([a,b],e)
        self.assertEqual(a["status"],"AMBIGUOUS_LINE_ASSOCIATION")
        self.assertEqual(b["status"],"AMBIGUOUS_LINE_ASSOCIATION")
        e["candidates"][0]["edge_touching"]=True
        a=satellite("a");associate_trails([a],e)
        self.assertEqual(a["status"],"NO_UNIQUE_LINE_CANDIDATE_NOT_NONDETECTION")


    def test_diagnostics_distinguish_star_source_and_moving_conflicts(self):
        s=[S(x=10,y=10,saturated=False),S(x=14,y=10,saturated=False)]
        r=associate_moving([],{"a":obj(row(10)),"b":obj(row(14))},s,
            {"HIP 1":S(x=10,y=11)},sample_scope="EXACT_CALLER_TIME")
        d=r[0]["point_association_diagnostics"]
        self.assertEqual(d["source_count"],2)
        self.assertEqual(d["conflict_reasons"],["MULTIPLE_POINT_SOURCES","CATALOG_STAR_PROXIMITY","COMPETING_MOVING_OBJECT"])
        self.assertEqual(d["sources"][0]["stellar_conflicts"]["nearest"],[dict(catalog_id="HIP 1",residual_px=1.)])
        self.assertEqual(d["sources"][0]["other_moving_keys"],["b"])
        self.assertEqual(r[0]["status"],"AMBIGUOUS_MOVING_ASSOCIATION")

    def test_diagnostic_limits_do_not_change_ambiguity(self):
        s=[S(x=10,y=10,saturated=False)]*20
        stars={str(i):S(x=10,y=10) for i in range(12)}
        r=associate_moving([],{"a":obj(row(10))},s,stars,sample_scope="EXACT_CALLER_TIME")[0]
        d=r["point_association_diagnostics"]
        self.assertEqual(d["source_count"],20)
        self.assertEqual(len(d["sources"]),16)
        self.assertTrue(d["sources_truncated"])
        self.assertEqual(d["sources"][0]["stellar_conflicts"]["count"],12)
        self.assertEqual(len(d["sources"][0]["stellar_conflicts"]["nearest"]),8)
        self.assertEqual(r["status"],"AMBIGUOUS_MOVING_ASSOCIATION")


    def test_tight_exact_satellite_geometry_is_strictly_bounded(self):
        # A satellite point near a catalog star outside the stellar gate.
        sources=[S(x=10,y=10,saturated=False)]
        stars={"HIP 1":S(x=13.3,y=10)}
        satellite=dict(obj(row(10)),point_eligible=True,exposure_path_px=[[10,10]]*5)
        precision=dict(training_count=6,withheld_count=3,max_reprojection_px=.1,used_source_indices=[],
            hulls=[[[1,0,-20],[-1,0,0],[0,1,-20],[0,-1,0]]]*2)
        def solve(s=sources,st=stars,o=satellite,p=precision,scope="EXACT_CALLER_TIME",extra=None):
            return associate_moving([],dict(a=o,**(extra or {})),s,st,sample_scope=scope,precision=p)[0]
        r=solve()
        self.assertEqual(r["status"],"GEOMETRIC_POINT_CANDIDATE")
        self.assertEqual(r["association"]["basis"],"TIGHT_EXACT_SATELLITE_POINT_GEOMETRY")
        for kwargs in (dict(p=None),dict(scope="UNKNOWN_TIME_WINDOW"),
            dict(st={"HIP 1":S(x=12.9,y=10)}),dict(s=[S(x=13.3,y=10,saturated=False)]),
            dict(o=dict(satellite,exposure_path_px=None)),
            dict(o=dict(satellite,exposure_path_px=[[10,10]]*4+[[11,10]])),
            dict(p=dict(precision,used_source_indices=[0])),
            dict(p=dict(precision,hulls=[[[1,0,-10]]]*2)),
            dict(extra={"b":obj(row(10))}),
            dict(s=sources+[S(x=12,y=10,saturated=False)])):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(solve(**kwargs)["status"],"AMBIGUOUS_MOVING_ASSOCIATION")

    def test_precision_evidence_final_projection_and_hulls(self):
        from sagaastro.discovery_motion import local_precision_evidence
        from importlib.util import find_spec
        if not all(find_spec(x) for x in ("numpy","scipy")):self.skipTest("geometry dependencies absent")
        pts=[(0,0),(20,0),(20,20),(0,20),(5,5),(15,15),(1,1),(19,1),(10,19)]
        sources=[S(x=x,y=y) for x,y in pts];stars={str(i):S(x=x,y=y) for i,(x,y) in enumerate(pts)}
        matches=[dict(source_index=i,catalog_id=str(i)) for i in range(len(pts))]
        r=local_precision_evidence(sources,stars,matches[:6],matches[6:])
        self.assertIsNotNone(r);self.assertEqual(r["max_reprojection_px"],0.)
        sources[-1].x+=.6
        self.assertIsNone(local_precision_evidence(sources,stars,matches[:6],matches[6:]))


    def test_long_sweep_does_not_erase_stars_and_only_unique_nonstellar_point(self):
        from sagaastro.satellite_window import SCOPE
        s=[S(x=10,y=10,saturated=False),S(x=30,y=10,saturated=False)]
        stars={"star":S(x=10,y=10)}
        target=dict(obj(row(10),row(30)),sampling_scope=SCOPE)
        items=[dict(source_index=0,status="GEOMETRIC_POINT_CANDIDATE")]
        r=associate_moving(items,{"a":target},s,stars,sample_scope="UNKNOWN_TIME_WINDOW")[0]
        self.assertEqual(items[0]["status"],"GEOMETRIC_POINT_CANDIDATE")
        self.assertEqual(r["status"],"SAMPLED_POINT_COINCIDENCE")
        self.assertEqual(r["detected_points"],[[30,10]])
        self.assertEqual(r["time_solution"],"NOT_ESTABLISHED")
        for other,want in ((dict(target,window_budget_unresolved=True),"WINDOW_REFINEMENT_BUDGET_UNRESOLVED"),
                            (dict(target,samples=[row(10)]),"AMBIGUOUS_MOVING_ASSOCIATION"),
                            (dict(target,samples=[row(33)]),"SAMPLED_PREDICTION_ONLY")):
            self.assertEqual(associate_moving([],{"a":other},s,stars,sample_scope="UNKNOWN_TIME_WINDOW")[0]["status"],want)
        s.append(S(x=34,y=10,saturated=False))
        self.assertEqual(associate_moving([],{"a":target},s,stars,sample_scope="UNKNOWN_TIME_WINDOW")[0]["status"],"AMBIGUOUS_MOVING_ASSOCIATION")
        s.pop()
        self.assertEqual(associate_moving([],{"a":target,"b":obj(row(30))},s,stars,sample_scope="UNKNOWN_TIME_WINDOW")[0]["status"],"AMBIGUOUS_MOVING_ASSOCIATION")
