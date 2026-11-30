import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","numpy","cv2")),"FITS dependencies absent")
class WCSTests(unittest.TestCase):
    def test_known_reference_pixel_and_line(self):
        import numpy as np
        from astropy.io import fits
        from astropy.wcs import WCS
        from sagaastro.photo import analyze_photo
        w=WCS(naxis=2);w.wcs.crpix=[51,61];w.wcs.crval=[120,30]
        w.wcs.cdelt=[-.01,.01];w.wcs.ctype=["RA---TAN","DEC--TAN"];w.wcs.radesys="ICRS"
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"sky.fits"
            a=np.zeros((128,128),np.uint16);a[59:62,49:52]=4000;a[90,20:100]=4000
            fits.PrimaryHDU(a,header=w.to_header()).writeto(p)
            r=analyze_photo(p,root/"out",black=0,white=4000)
            q=r["wcs_coordinates"]
            self.assertEqual(q["status"],"HEADER_CELESTIAL_UNVERIFIED")
            coord=q["points"][0]["coordinate"]
            self.assertAlmostEqual(coord["ra_deg"],120,places=6)
            self.assertAlmostEqual(coord["dec_deg"],30,places=6)
            self.assertEqual(len(q["linear_features"]),1)
            self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
    def test_absent_and_unsupported(self):
        from astropy.io.fits import Header
        from sagaastro.fits_wcs import inspect_header
        self.assertEqual(inspect_header(Header())["status"],"ABSENT")
        h=Header();h["CTYPE1"]="RA---TAN-SIP";h["CTYPE2"]="DEC--TAN-SIP"
        self.assertEqual(inspect_header(h)["status"],"UNSUPPORTED_PROJECTION")
