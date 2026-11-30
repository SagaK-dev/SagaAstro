import tempfile,unittest,json,hashlib
from pathlib import Path
from unittest.mock import patch
from sagaastro.review import create_review
from sagaastro.evaluation import main as evaluate

class ReviewTests(unittest.TestCase):
    def test_immutable_annotation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"diagnostic.json";o=Path(d)/"review.json"
            data=json.dumps(dict(format_version=1,track_id=2,model_status="CALLER_SUPPLIED_FIXED_ASSUMPTION_NOT_CALIBRATED")).encode()
            p.write_bytes(data)
            r=create_review(p,o,label="AIRCRAFT_CANDIDATE",reviewer="test")
            self.assertEqual(r["scientific_confirmation"],"NOT_ESTABLISHED")
            self.assertEqual(r["diagnostic_sha256"],hashlib.sha256(data).hexdigest())
            self.assertEqual(p.read_bytes(),data)
            with self.assertRaises(FileExistsError): create_review(p,o,label="UNKNOWN",reviewer="test")
    def test_reject_confirmed_label(self):
        with self.assertRaises(ValueError): create_review("missing","unused",label="METEOR_CONFIRMED",reviewer="test")
    def test_evaluate_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.json";o=Path(d)/"result.json"
            p.write_text(json.dumps(dict(dataset_id="fixture",timebase="synthetic seconds",label_source="test",truth=[[1,2]],predictions=[[1,2]],reviewed_intervals=[[0,10]])))
            with patch("sys.argv",["evaluate",str(p),str(o)]): evaluate()
            r=json.loads(o.read_text())
            self.assertEqual(r["tp"],1)
            self.assertEqual(r["independent_evaluation"],"NOT_ESTABLISHED")
