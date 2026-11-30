import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo_dataset import evaluate_dataset

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class DatasetTests(unittest.TestCase):
    def test_micro_counts_and_reject_duplicate_or_escape(self):
        import numpy as np
        from PIL import Image
        from sagaastro.photo import analyze_photo
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);entries=[]
            for i in range(2):
                a=np.zeros((128,128),np.uint8);a[40:43,30:33]=180+i
                source=f"{i}.png";report=f"out-{i}";label=f"label-{i}.json"
                Image.fromarray(a).save(root/source)
                r=analyze_photo(root/source,root/report)
                obj=dict(dataset_id="demo",label_source="synthetic",source_sha256=r["source"]["sha256"],
                         coordinate_frame="ZERO_BASED_SOURCE_PIXEL_CENTERS",reviewed_full_raster=True,
                         points=[[31,41]] if i==0 else [[31,41],[100,100]],lines=[])
                (root/label).write_text(json.dumps(obj))
                entries.append(dict(source=source,report_dir=report,labels=label))
            m=root/"dataset.json"
            def write(rows):m.write_text(json.dumps(dict(format_version=1,dataset_id="demo",entries=rows)))
            write(entries);r=evaluate_dataset(m)
            self.assertEqual(r["evaluated_photos"],2)
            self.assertEqual(r["totals"]["points"]["tp"],2)
            self.assertEqual(r["totals"]["points"]["fn"],1)
            self.assertAlmostEqual(r["totals"]["points"]["recall"],2/3)
            self.assertIsNone(r["totals"]["lines"]["f1"])
            write([entries[0],entries[0]])
            with self.assertRaisesRegex(ValueError,"duplicate source"):evaluate_dataset(m)
            write([dict(entries[0],source="../outside.png")])
            with self.assertRaisesRegex(ValueError,"inside manifest"):evaluate_dataset(m)
