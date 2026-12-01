import unittest,tempfile,json,hashlib
from pathlib import Path
from sagaastro.catalog_manage import inspect_catalog

class CatalogManageTests(unittest.TestCase):
    def test_name_search_counts_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);c=p/"stars.csv";m=p/"manifest.json";l=p/"labels.json"
            raw=b"id,ra_deg,dec_deg,magnitude\nalpha,10,20,2\nbeta,30,40,1\ngamma,50,60,\n"
            c.write_bytes(raw);digest=hashlib.sha256(raw).hexdigest()
            m.write_text(json.dumps(dict(name="fixture",version="1",source_url="fixture",license="fixture",frame="ICRS",epoch="J2000.0",sha256=digest)))
            l.write_text(json.dumps(dict(format_version=1,catalog_sha256=digest,source="fixture",license="fixture",names={"alpha":"Alpha Star","beta":"Beta Star"},segments=[dict(name="fixture",a="alpha",b="beta")])))
            r=inspect_catalog(c,m,l,query="STAR",limit=1)
            self.assertEqual((r["rows_total"],r["named_count"],r["unnamed_count"],r["segments_count"]),(3,2,1,1))
            self.assertEqual(r["matched_count"],2);self.assertTrue(r["truncated"])
            self.assertEqual(r["results"][0]["id"],"beta");self.assertFalse(r["rights_verified"])
            self.assertEqual(inspect_catalog(c,m,l,query="gamma")["results"][0]["name"],None)
            with c.open("ab") as f:f.write(b"\n")
            with self.assertRaises(ValueError):inspect_catalog(c,m,l)
