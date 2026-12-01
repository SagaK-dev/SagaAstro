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


def long_report(i,*items,overflow=False):
    from sagaastro.satellite_window import SCOPE
    rows=[]
    for item in items:
        item=dict(item,sampling_scope=SCOPE,window_budget_unresolved=overflow,
            window_search=dict(method=SCOPE,coarse_count=len(item["samples"]),refined_count=0,
                               refinement=dict(truncated=overflow)))
        item["association"]=dict(item["association"],basis="LONG_WINDOW_NONSTELLAR_SAMPLED_COINCIDENCE")
        rows.append(item)
    r=report(i,*rows,scope=SCOPE)
    r.update(end_utc=utc(7200),satellite_long_window=dict(coarse_total=sum(len(x["samples"]) for x in rows) or 1,
        refined_total=0,any_refinement_truncated=overflow))
    return r

class LongSequenceTests(unittest.TestCase):
    def test_mixed_scopes_and_multiple_complete_paths(self):
        rows=[long_report(1,sat("SATELLITE:1",[1,2,3])),
              report(2,sat("SATELLITE:1",[11,12])),
              long_report(3,sat("SATELLITE:1",[21,22,999]))]
        out=correlate_satellite_sequence(rows,cfg((10,10),(10,10)))
        self.assertEqual(out["status"],"UNIQUE_SAMPLED_SEQUENCE_CANDIDATE")
        self.assertEqual(out["trials"][0]["compatible_path_count"],2)
        self.assertEqual(out["time_solution"],"NOT_ESTABLISHED")
        self.assertEqual(out["trials"][0]["sample_counts"],[3,2,3])
        self.assertEqual([len(p["compatible_samples"]) for p in out["trials"][0]["photos"]],[2,2,2])

    def test_competing_ids_and_unresolved_budget(self):
        a=long_report(1,sat("SATELLITE:1",[1]),sat("SATELLITE:2",[2]))
        b=long_report(2,sat("SATELLITE:1",[11]),sat("SATELLITE:2",[12]))
        self.assertEqual(correlate_satellite_sequence([a,b],cfg((10,10)))["status"],"COMPETING_SAMPLED_SEQUENCES")
        b["satellite_long_window"]["any_refinement_truncated"]=True
        r=correlate_satellite_sequence([a,b],cfg((10,10)))
        self.assertEqual(r["status"],"SEQUENCE_SEARCH_BUDGET_UNRESOLVED")
        self.assertEqual(r["candidate_keys"],[])
        self.assertEqual(r["unresolved_long_window_photos"],[2])

    def test_large_long_sample_set_and_bad_audit(self):
        a=long_report(1,sat("SATELLITE:1",list(range(600))))
        b=long_report(2,sat("SATELLITE:1",[610]))
        r=correlate_satellite_sequence([a,b],cfg((20,20)))
        self.assertEqual(r["trials"][0]["compatible_path_count"],1)
        self.assertEqual(r["trials"][0]["sample_counts"],[600,1])
        a["items"][0]["window_search"]["coarse_count"]=599
        with self.assertRaises(ValueError):correlate_satellite_sequence([a,b],cfg((20,20)))

    def test_long_ambiguous_or_missing_evidence_not_promoted(self):
        a=long_report(1,sat("SATELLITE:1",[1]))
        b=long_report(2,sat("SATELLITE:1",[11],status="AMBIGUOUS_MOVING_ASSOCIATION"))
        self.assertEqual(correlate_satellite_sequence([a,b],cfg((10,10)))["status"],"NO_COMPLETE_SAMPLED_SEQUENCE")
        b=long_report(2,sat("SATELLITE:1",[11],sha="different"))
        self.assertEqual(correlate_satellite_sequence([a,b],cfg((10,10)))["status"],"NO_COMPLETE_SAMPLED_SEQUENCE")


def hypothesis(item,other=(),residual=0.):
    item=dict(item)
    point=item["detected_points"][0]
    item["samples"]=[dict(s,pixel_xy=[point[0]+residual,point[1]]) for s in item["samples"]]
    item["sequence_point_hypothesis"]=dict(policy="SINGLE_NONSTELLAR_SATELLITE_ONLY_WIDE_GATE_V1",
        source_index=0,point=point,stellar_conflict_count=0,other_moving_keys=list(other),
        sampled_matches=[dict(utc=s["utc"],residual_px=residual) for s in item["samples"]],gate_px=5.)
    item["association"]=dict(sampled_matches=item["sequence_point_hypothesis"]["sampled_matches"])
    return item

class CompetitionTests(unittest.TestCase):
    def frames(self,rival_times=(12,32),rival_residual=3.):
        a,b="SATELLITE:1","SATELLITE:2"
        # Both catalog IDs evaluated in every frame; first frame is anchor.
        first=report(1,hypothesis(sat(a,[1])),dict(sat(b,[],status="SAMPLED_PREDICTION_ONLY"),detected_points=[]))
        middle=report(2,hypothesis(sat(a,[11],status="AMBIGUOUS_MOVING_ASSOCIATION"),[b]),
            hypothesis(sat(b,[rival_times[0]],status="AMBIGUOUS_MOVING_ASSOCIATION"),[a],rival_residual))
        last=report(3,hypothesis(sat(a,[21],status="AMBIGUOUS_MOVING_ASSOCIATION"),[b]),
            hypothesis(sat(b,[rival_times[1]],status="AMBIGUOUS_MOVING_ASSOCIATION"),[a],rival_residual))
        return [first,middle,last]

    def test_anchored_recovery_preserves_per_photo_status(self):
        rows=self.frames()
        out=correlate_satellite_sequence(rows,cfg((9,11),(9,11)))
        self.assertEqual(out["status"],"UNIQUE_ANCHORED_SAMPLED_COMPETITION_CANDIDATE")
        self.assertEqual(out["candidate_keys"],["SATELLITE:1"])
        self.assertEqual(rows[1]["items"][0]["status"],"AMBIGUOUS_MOVING_ASSOCIATION")
        self.assertEqual(out["identity"],"NOT_ESTABLISHED")

    def test_wide_rival_blocks_even_if_tight_gate_fails(self):
        rows=self.frames((11,21))
        rows[0]["items"][1]=hypothesis(sat("SATELLITE:2",[1]),residual=3.)
        out=correlate_satellite_sequence(rows,cfg((9,11),(9,11)))
        self.assertEqual(out["status"],"COMPETING_WIDE_GATE_SEQUENCES")
        self.assertEqual(out["candidate_keys"],[])

    def test_missing_anchor_or_unrepresented_rival_blocks(self):
        rows=self.frames()
        rows[0]["items"][0]["status"]="AMBIGUOUS_MOVING_ASSOCIATION"
        out=correlate_satellite_sequence(rows,cfg((9,11),(9,11)))
        self.assertEqual(out["competition_resolution"]["status"],"NO_ANCHORED_UNIQUE_COMPETITION_CANDIDATE")
        rows=self.frames();rows[1]["items"][1].pop("sequence_point_hypothesis")
        out=correlate_satellite_sequence(rows,cfg((9,11),(9,11)))
        self.assertEqual(out["competition_resolution"]["status"],"UNREPRESENTED_COMPETING_HYPOTHESIS")
        self.assertEqual(out["candidate_keys"],[])

    def test_sample_tampering_and_alignment_diagnostics(self):
        rows=self.frames()
        rows[1]["items"][0]["sequence_point_hypothesis"]["sampled_matches"][0]["residual_px"]=1.
        with self.assertRaises(ValueError):correlate_satellite_sequence(rows,cfg((9,11),(9,11)))
        a=long_report(1,sat("SATELLITE:1",[1]))
        b=long_report(2,sat("SATELLITE:1",[11]))
        b["status"]="ALIGNMENT_UNRESOLVED"
        out=correlate_satellite_sequence([a,b],cfg((10,10)))
        self.assertEqual(out["status"],"SEQUENCE_ALIGNMENT_UNRESOLVED")
        self.assertEqual(out["unresolved_long_window_alignment_photos"],[2])


    def test_stellar_only_rival_exclusion_is_narrow_and_audited(self):
        rows=self.frames()
        item=rows[0]["items"][1]
        item["status"]="AMBIGUOUS_MOVING_ASSOCIATION"
        d=dict(sources_truncated=False,source_count=1,sources=[dict(
            stellar_conflicts=dict(count=1,nearest=[dict(residual_px=.03)]),
            minimum_residual_px=3.6,other_moving_keys=[])])
        item["point_association_diagnostics"]=d
        out=correlate_satellite_sequence(rows,cfg((9,11),(9,11)))
        self.assertEqual(out["status"],"UNIQUE_ANCHORED_SAMPLED_COMPETITION_CANDIDATE")
        self.assertEqual(out["competition_resolution"]["excluded_stellar_only"][0]["photo"],1)
        for change in ("tight","weak_star","truncated","other_moving"):
            from copy import deepcopy
            r=deepcopy(rows)
            audit=r[0]["items"][1]["point_association_diagnostics"]
            e=audit["sources"][0]
            if change=="tight":e["minimum_residual_px"]=2.
            elif change=="weak_star":e["stellar_conflicts"]["nearest"][0]["residual_px"]=.51
            elif change=="truncated":audit["sources_truncated"]=True
            else:e["other_moving_keys"]=["SATELLITE:1"]
            out=correlate_satellite_sequence(r,cfg((9,11),(9,11)))
            self.assertEqual(out["competition_resolution"]["status"],"UNREPRESENTED_COMPETING_HYPOTHESIS")
            self.assertEqual(out["candidate_keys"],[])
