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
