import unittest,tempfile,json
from pathlib import Path
from math import dist
from importlib.util import find_spec
from sagaastro.photo_evaluation import metrics,line_distance,evaluate

class MetricTests(unittest.TestCase):
    def test_maximum_cardinality_and_empty(self):
        r=metrics([(0,0),(2,0)],[(1,0),(-1,0)],dist,1.1)
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(2,0,0))
        self.assertIsNone(metrics([],[],dist,2)["f1"])
    def test_unordered_endpoints(self):
        self.assertEqual(line_distance(((0,0),(20,0)),((20,1),(0,1))),1)

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class PhotoEvaluationTests(unittest.TestCase):
    def test_source_bound_report(self):
        import numpy as np
        from PIL import Image
        from sagaastro.photo import analyze_photo
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"sky.png"
            a=np.zeros((128,128),np.uint8);a[40:43,30:33]=180;a[80,20:100]=200
            Image.fromarray(a).save(p)
            r=analyze_photo(p,root/"out")
            label=dict(dataset_id="fixture",label_source="synthetic",source_sha256=r["source"]["sha256"],
                       coordinate_frame="ZERO_BASED_SOURCE_PIXEL_CENTERS",reviewed_full_raster=True,
                       points=[[31,41],[100,110]],lines=[[[99,80],[20,80]]])
            path=root/"labels.json";path.write_text(json.dumps(label))
            q=evaluate(p,root/"out",path)
            self.assertEqual((q["points"]["tp"],q["points"]["fn"]),(1,1))
            self.assertEqual(q["lines"]["f1"],1)
            self.assertEqual(q["independent_evaluation"],"NOT_ESTABLISHED")
            label["reviewed_full_raster"]=False;path.write_text(json.dumps(label))
            with self.assertRaises(ValueError):evaluate(p,root/"out",path)
            label["reviewed_full_raster"]=True;label["source_sha256"]="wrong";path.write_text(json.dumps(label))
            with self.assertRaises(ValueError):evaluate(p,root/"out",path)
