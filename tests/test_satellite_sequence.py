import unittest
from datetime import datetime,timezone,timedelta
from sagaastro.satellite_sequence import correlate_satellite_sequence,validate_sequence,_paths
from itertools import product
import random

T=datetime(2019,12,10,12,tzinfo=timezone.utc)
def utc(s):return (T+timedelta(seconds=s)).isoformat()
def sat(key,seconds,status="SAMPLED_POINT_COINCIDENCE",sha="a",residual=.1):
    return dict(key=key,kind="SATELLITE",status=status,tle_sha256=sha,point_eligible=True,detected_points=[[100,100]],
        samples=[dict(utc=utc(s),status="PREDICTED",pixel_xy=[100,100]) for s in seconds],
        association=dict(sampled_matches=[dict(utc=utc(s),residual_px=residual) for s in seconds]))
def report(i,*items,scope="BOUNDED_SHORT_WINDOW_SAMPLES_NOT_CONTINUOUS"):
    return dict(source_sha256=str(i),site=dict(latitude_deg=0,longitude_deg=0,height_m=0),
        status="CANDIDATE_LIST_AVAILABLE",satellite_sampling_scope=scope,
        start_utc=utc(0),end_utc=utc(120),items=list(items))
def cfg(*gaps):return dict(adjacent_gap_s=[list(x) for x in gaps])

class SequenceTests(unittest.TestCase):
    def test_global_path_eliminates_dead_ends(self):
        rows=[report(1,sat("SATELLITE:1",[0,2,8])),report(2,sat("SATELLITE:1",[10,12,18])),
              report(3,sat("SATELLITE:1",[22]))]
        out=correlate_satellite_sequence(rows,cfg((10,10),(10,10)))
        self.assertEqual(out["status"],"UNIQUE_SAMPLED_SEQUENCE_CANDIDATE")
        self.assertEqual(out["time_solution"],"NOT_ESTABLISHED")
        self.assertEqual(out["trials"][0]["compatible_path_count"],1)
        self.assertEqual([[s["utc"] for s in p["compatible_samples"]] for p in out["trials"][0]["photos"]],[[utc(2)],[utc(12)],[utc(22)]])
    def test_competing_satellites_and_timing_conflict(self):
        a=report(1,sat("SATELLITE:1",[1]),sat("SATELLITE:2",[2]))
        b=report(2,sat("SATELLITE:1",[11]),sat("SATELLITE:2",[12]))
        self.assertEqual(correlate_satellite_sequence([a,b],cfg((10,10)))["status"],"COMPETING_SAMPLED_SEQUENCES")
        self.assertEqual(correlate_satellite_sequence([a,b],cfg((1,2)))["status"],"NO_COMPLETE_SAMPLED_SEQUENCE")
        self.assertEqual(correlate_satellite_sequence([b,a],cfg((10,10)))["status"],"NO_COMPLETE_SAMPLED_SEQUENCE")
    def test_incomplete_or_ambiguous_or_coarse_not_promoted(self):
        a=report(1,sat("SATELLITE:1",[1]))
        for b in (report(2),report(2,sat("SATELLITE:1",[11],status="AMBIGUOUS_MOVING_ASSOCIATION")),
                  report(2,sat("SATELLITE:1",[11],status="GEOMETRIC_LINE_CANDIDATE")),
                  report(2,sat("SATELLITE:1",[11],sha="b")),
                  report(2,sat("SATELLITE:1",[11],residual=2.1)),
                  report(2,sat("SATELLITE:1",[11]),scope="COARSE_NOT_PASS_SEARCH")):
            self.assertEqual(correlate_satellite_sequence([a,b],cfg((10,10)))["status"],"NO_COMPLETE_SAMPLED_SEQUENCE")
        with self.assertRaises(ValueError):correlate_satellite_sequence([a,a],cfg((10,10)))
        with self.assertRaises(ValueError):correlate_satellite_sequence([a,dict(report(2),site={})],cfg((10,10)))
    def test_gap_validation(self):
        for value in (None,cfg(),cfg((0,1)),cfg((2,1)),cfg((1,601)),cfg((True,2)),cfg((1,float("nan")))):
            with self.assertRaises(ValueError):validate_sequence(value,2)
    def test_dynamic_program_against_exhaustive_small_cases(self):
        rng=random.Random(43)
        for _ in range(100):
            layers=[[(T+timedelta(seconds=t),.1) for t in sorted(rng.sample(range(16),4))] for i in range(3)]
            gaps=[(1,5),(2,6)]
            count,viable=_paths(layers,gaps)
            brute=[p for p in product(range(4),repeat=3) if all(lo<=(layers[i+1][p[i+1]][0]-layers[i][p[i]][0]).total_seconds()<=hi for i,(lo,hi) in enumerate(gaps))]
            self.assertEqual(count,len(brute))
            self.assertEqual(viable,[sorted({p[i] for p in brute}) for i in range(3)])
