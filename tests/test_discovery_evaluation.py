import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.discovery_evaluation import score_photo

def report(items,status="CANDIDATE_LIST_AVAILABLE"):
    return dict(items=items,status=status,geometry=dict(source_width=200,source_height=200,scale_x=2.,scale_y=2.))
def row(key,status="GEOMETRIC_POINT_CANDIDATE",p=(10,10)):
    return dict(key=key,kind=key.split(":")[0],status=status,detected_points=[list(p)])
def truth(key,p,feature="POINT"):return dict(key=key,feature=feature,coordinates=p)

class ScoreTests(unittest.TestCase):
    def test_identity_localization_and_misses(self):
        r=report([row("STAR:a"),row("STAR:b",p=(50,50)),row("STAR:false"),row("BODY:moon","SAMPLED_POINT_COINCIDENCE")])
        t=[truth("STAR:a",[20.5,20.5]),truth("STAR:b",[20.5,20.5]),truth("STAR:missing",[10,10]),truth("BODY:moon",[20.5,20.5])]
        s=score_photo(r,t,point_gate=3,line_gate=5,include_sampled=False)["by_kind"]
        self.assertEqual([s["STAR"]["identity"][k] for k in ("tp","fp","fn")],[2,1,1])
        self.assertEqual([s["STAR"]["identity_and_position"][k] for k in ("tp","fp","fn")],[1,2,2])
        self.assertEqual(s["BODY"]["identity"]["fn"],1)
        self.assertEqual(score_photo(r,t,point_gate=3,line_gate=5,include_sampled=True)["by_kind"]["BODY"]["identity"]["tp"],1)
    def test_abstention_empty_and_line(self):
        t=[truth("STAR:a",[20,20])]
        s=score_photo(report([],"ALIGNMENT_UNRESOLVED"),t,point_gate=3,line_gate=5,include_sampled=False)["by_kind"]
        self.assertEqual(s["STAR"]["identity"]["fn"],1);self.assertIsNone(s["BODY"]["identity"]["recall"])
        r=report([dict(key="SATELLITE:1",kind="SATELLITE",status="GEOMETRIC_LINE_CANDIDATE",detected_segments=[[[10,10],[20,20]]])])
        s=score_photo(r,[truth("SATELLITE:1",[[40.5,40.5],[20.5,20.5]],"LINE")],point_gate=3,line_gate=5,include_sampled=False)["by_kind"]
        self.assertEqual(s["SATELLITE"]["identity_and_position"]["tp"],1)
        with self.assertRaises(ValueError):score_photo(r,t+t,point_gate=3,line_gate=5,include_sampled=False)

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","sgp4","numpy","cv2","PIL","scipy")),"discovery dependencies absent")
class ReviewTests(unittest.TestCase):
    def test_full_batch_review(self):
        from sagaastro.discovery_batch import run_batch
        from sagaastro.discovery_evaluation import template,evaluate
        from test_target_search import fixture,L1,L2
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);cfg,expected=fixture(p,"SATELLITE");old=json.loads(cfg.read_text())
            (p/"sats.json").write_text(json.dumps([dict(name="ISS fixture",line1=L1,line2=L2,source="fixture")]))
            obj=dict(format_version=1,site=old["site"],catalog=old["catalog"],manifest=old["manifest"],labels=old["labels"],satellites="sats.json",
                allow_prediction=False,photos=[dict(file=old["photos"][0]["file"],start_utc=old["photos"][0]["utc_mid"],end_utc=old["photos"][0]["utc_mid"],azimuth_deg=None,azimuth_tolerance_deg=45,horizontal_fov=None,exposure_s=.01)])
            cfg.write_text(json.dumps(obj));out=p/"out";run_batch(cfg,out)
            labels=p/"labels-review.json";r=template(cfg,out,labels,dataset_id="synthetic",label_source="fixture generator")
            self.assertEqual(r["photos"][0]["objects"],[])
            with self.assertRaises(ValueError):evaluate(cfg,out,labels)
            # Ground truth derived from the generator, not the discovery report.
            r["photos"][0].update(reviewed_full_raster=True,objects=[truth("SATELLITE:25544",expected[0]),truth("STAR:0",[40,45]),truth("STAR:missing",[15,15])])
            labels.write_text(json.dumps(r));s=evaluate(cfg,out,labels)
            self.assertEqual(s["policies"]["strict_candidates"]["by_kind"]["SATELLITE"]["identity_and_position"]["tp"],1)
            self.assertGreaterEqual(s["policies"]["strict_candidates"]["by_kind"]["STAR"]["identity"]["fn"],1)
            r["photos"][0]["source_sha256"]="0"*64;labels.write_text(json.dumps(r))
            with self.assertRaises(ValueError):evaluate(cfg,out,labels)


class PatternGeometryTests(unittest.TestCase):
    def test_named_endpoints_order_and_wrong_identity(self):
        def edge(a,b,xy,supported=None):
            e=dict(a=a,b=b,points=xy)
            if supported is not None:e["supported"]=supported
            return e
        key="CONSTELLATION:fixture"
        t=[truth(key,[edge("a","b",[[20.5,20.5],[40.5,40.5]])],"PATTERN_EDGES")]
        for edges,status,expected in [
            ([edge("b","a",[[20,20],[10,10]],True)],"PATTERN_CANDIDATE",(1,0,0)),
            ([edge("a","c",[[10,10],[20,20]],True)],"PATTERN_CANDIDATE",(0,1,1)),
            ([edge("a","b",[[20,20],[10,10]],True)],"PATTERN_CANDIDATE",(0,1,1)),
            ([edge("a","b",[[10,10],[20,20]],False)],"PREDICTED_PATTERN_ONLY",(1,0,0))]:
            with self.subTest(status=status,expected=expected):
                r=report([dict(key=key,kind="CONSTELLATION",status=status,pattern_edges=edges)])
                s=score_photo(r,t,point_gate=3,line_gate=5,include_sampled=False)
                m=s["reviewed_pattern_edges"][0]["metrics"]
                self.assertEqual(tuple(m[k] for k in ("tp","fp","fn")),expected)
                self.assertEqual(s["by_kind"]["CONSTELLATION"]["identity_and_position"]["tp"],
                    int(expected==(1,0,0) and status=="PATTERN_CANDIDATE"))
        s=score_photo(report([]),t,point_gate=3,line_gate=5,include_sampled=False)
        self.assertEqual(s["reviewed_pattern_edges"][0]["metrics"]["fn"],1)
        duplicate=t[0]["coordinates"]*2
        with self.assertRaises(ValueError):
            score_photo(report([]),[truth(key,duplicate,"PATTERN_EDGES")],point_gate=3,line_gate=5,include_sampled=False)
    def test_duplicate_prediction_only_keys_rejected(self):
        x=row("STAR:a","PREDICTED_ONLY")
        with self.assertRaises(ValueError):
            score_photo(report([x,x]),[],point_gate=3,line_gate=5,include_sampled=False)
