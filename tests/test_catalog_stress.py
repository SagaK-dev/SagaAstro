import unittest
from sagaastro.catalog_stress import regression_gate,EXPECTED_SOURCE_SHA256,EXPECTED_SUBSET_SHA256

class GateTests(unittest.TestCase):
    def fixture(self):
        rows=[]
        for field,fov in ((124,50.),(124,None),(125,70.),(125,None),("blank",None)):
            blank=field=="blank";tp=0 if blank else 23
            rows.append(dict(field=field,supplied_fov_deg=fov,truth_star_count=0 if blank else 24,status="INSUFFICIENT_SOLVER_SOURCES" if blank else "CANDIDATE_LIST_AVAILABLE",
                metrics=dict(identity_and_position=dict(tp=tp,fp=0,fn=0 if blank else 1))))
        return dict(catalog_import=dict(source_sha256=EXPECTED_SOURCE_SHA256,catalog_sha256=EXPECTED_SUBSET_SHA256),cases=rows)
    def test_regression_gate(self):
        r=self.fixture();self.assertEqual(regression_gate(r)["status"],"PASS")
        r["cases"][0]["metrics"]["identity_and_position"]["fp"]=1
        self.assertEqual(regression_gate(r)["status"],"FAIL")
        r=self.fixture();r["cases"].pop();self.assertEqual(regression_gate(r)["status"],"FAIL")
        r=self.fixture();r["catalog_import"]["source_sha256"]="0"*64
        self.assertEqual(regression_gate(r)["status"],"FAIL")
