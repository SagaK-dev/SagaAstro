import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo import analyze_photo,verify_photo
from sagaastro.photo_input import load_photo

@unittest.skipUnless(all(find_spec(x) for x in ("astropy","numpy","cv2")),"FITS dependencies absent")
class FitsTests(unittest.TestCase):
    def test_unsigned_fits_scaling_and_report(self):
        from astropy.io import fits
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"sky.fits"
            a=np.full((128,128),1000,np.uint16);a[40:43,30:33]=3000;a[80,20:100]=4000
            fits.PrimaryHDU(a).writeto(p)
            before=p.read_bytes()
            img,m=load_photo(p,black=1000,white=4000)
            self.assertEqual(int(img[0,0]),0)
            self.assertEqual(int(img[80,20]),255)
            self.assertEqual(m["conversion"]["bzero"],32768)
            r=analyze_photo(p,root/"out",black=1000,white=4000)
            self.assertEqual(len(r["point_sources"]),1)
            self.assertEqual(len(r["linear_features"]["candidates"]),1)
            self.assertEqual(verify_photo(root/"out",p)["status"],"CONSISTENT")
            self.assertEqual(p.read_bytes(),before)
            with self.assertRaises(ValueError):load_photo(p)
    def test_float_and_invalid_images(self):
        import numpy as np
        from astropy.io import fits
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            fits.PrimaryHDU(np.array([[-2.,0.],[1.,2.]],np.float32)).writeto(p/"float.fit")
            img,m=load_photo(p/"float.fit",black=-2,white=2)
            np.testing.assert_array_equal(img,[[0,128],[191,255]])
            fits.PrimaryHDU(np.array([[np.nan]],np.float32)).writeto(p/"nan.fit")
            with self.assertRaises(ValueError):load_photo(p/"nan.fit",black=0,white=1)
            fits.PrimaryHDU(np.zeros((2,2,2),np.uint8)).writeto(p/"cube.fit")
            with self.assertRaises(ValueError):load_photo(p/"cube.fit",black=0,white=1)
            fits.HDUList([fits.PrimaryHDU(np.zeros((2,2),np.uint8)),fits.ImageHDU(np.zeros((2,2))) ]).writeto(p/"multi.fit")
            with self.assertRaises(ValueError):load_photo(p/"multi.fit",black=0,white=1)
