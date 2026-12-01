import unittest,tempfile,json
from importlib.util import find_spec
from pathlib import Path
from hashlib import sha256
from sagaastro.photo_radiants import compare_endpoints,equatorial_ray,evaluate_radiants,ICRS

@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class GeometryTests(unittest.TestCase):
    def test_unordered_antipodal_and_off_plane(self):
        a=equatorial_ray(20,0);b=equatorial_ray(40,0);c=equatorial_ray(10,0)
        r=compare_endpoints(a,b,c)
        self.assertEqual(r,compare_endpoints(b,a,c))
        self.assertEqual(r["status"],"GREAT_CIRCLE_COMPATIBLE")
        self.assertTrue(r["antipodal_ambiguity"])
        self.assertEqual(compare_endpoints(a,b,equatorial_ray(190,0))["status"],"GREAT_CIRCLE_COMPATIBLE")
        self.assertEqual(compare_endpoints(a,b,equatorial_ray(10,15))["status"],"GREAT_CIRCLE_GATE_FAIL")
        self.assertEqual(compare_endpoints(a,a,c)["status"],"SPAN_UNRESOLVED")

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","numpy","cv2")),"FITS dependencies absent")
class RadiantTests(unittest.TestCase):
    def test_fits_comparison_and_binding(self):
        import numpy as np
        from astropy.io import fits
        from astropy.wcs import WCS
        from sagaastro.photo import analyze_photo
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"sky.fits";out=root/"out"
            w=WCS(naxis=2);w.wcs.crpix=[65,65];w.wcs.crval=[120,0];w.wcs.cdelt=[-.02,.02]
            w.wcs.ctype=["RA---TAN","DEC--TAN"];w.wcs.radesys="ICRS"
            a=np.zeros((128,128),np.uint16);a[64,20:100]=4000
            fits.PrimaryHDU(a,header=w.to_header()).writeto(p)
            r=analyze_photo(p,out,black=0,white=4000,utc="2020-01-01T00:00:00Z")
            q=dict(format_version=1,source_sha256=r["source"]["sha256"],
                photo_report_sha256=sha256((out/"photo-report.json").read_bytes()).hexdigest(),
                utc=r["utc"],frame=ICRS,radiants=[dict(id="on",name="Fixture on",ra_deg=125,dec_deg=0),
                dict(id="off",name="Fixture off",ra_deg=125,dec_deg=20)])
            path=root/"radiants.json"
            def write():path.write_text(json.dumps(q))
            write();result=evaluate_radiants(p,out,path)
            self.assertEqual(result["lines"][0]["compatible_ids"],["on"])
            self.assertEqual(result["membership"],"NOT_ESTABLISHED")
            q["frame"]="GEOCENTRIC_EQUATORIAL_J2000_BEFORE_EARTH_GRAVITY";write()
            with self.assertRaises(ValueError):evaluate_radiants(p,out,path)
            q["frame"]=ICRS;q["photo_report_sha256"]="wrong";write()
            with self.assertRaises(ValueError):evaluate_radiants(p,out,path)
