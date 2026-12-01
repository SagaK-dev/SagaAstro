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

Tight exact satellite point geometry: preserve the 5px wide candidate/conflict search. Only caller FOV (fixed pinhole), exact caller midpoint, explicit exposure with <=0.25px sampled displacement, one detected source, <=0.5px satellite residual, nearest competing catalog star >3px, no competing moving key, source unused in stellar fit, >=6 training and >=3 withheld final stellar reprojections all <=0.5px, and source inside both stellar convex hulls by >=1px may produce a candidate despite a wide-gate stellar rival. Record basis and evidence; these are fixed heuristic gates, not calibrated uncertainty or independent identification. Unknown time, fitted scale/radial, poor/extrapolated fit, overlapping star, multiple source/moving rivals still abstain. Adversarial near-star-only synthetic negative added using HIP 67494. No real-photo guarantee.
