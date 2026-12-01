import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo_input import explicit_utc
from sagaastro.photo import analyze_photo,verify_photo

class PhotoTimeTests(unittest.TestCase):
    def test_offset(self):
        self.assertEqual(explicit_utc("2020-01-01T09:00:00+09:00"),"2020-01-01T00:00:00+00:00")
        with self.assertRaises(ValueError):explicit_utc("2020-01-01T09:00:00")
        self.assertIsNone(explicit_utc(None))

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class PhotoTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from PIL import Image
        self.np=np;self.Image=Image
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name)
        self.image=np.full((128,128),10,dtype=np.uint8)
        self.image[40:43,30:33]=180
        self.image[80,20:100]=200
    def test_photo_and_integrity(self):
        p=self.root/"sky.png";self.Image.fromarray(self.image).save(p)
        original=p.read_bytes()
        r=analyze_photo(p,self.root/"result")
        self.assertEqual(len(r["point_sources"]),1)
        self.assertEqual(len(r["linear_features"]["candidates"]),1)
        self.assertEqual(r["motion"],"NOT_ESTABLISHED")
        self.assertEqual(p.read_bytes(),original)
        self.assertEqual(verify_photo(self.root/"result",p)["status"],"CONSISTENT")
        with self.assertRaises(FileExistsError):analyze_photo(p,self.root/"result")
        with (self.root/"result/overlay.png").open("ab") as f:f.write(b"x")
        self.assertEqual(verify_photo(self.root/"result",p)["status"],"INCONSISTENT")
    def test_formats(self):
        from sagaastro.photo_input import load_photo
        for ext in ("jpg","png","tiff","bmp","webp"):
            p=self.root/f"sky.{ext}";self.Image.fromarray(self.image).convert("RGB").save(p)
            image,meta=load_photo(p)
            self.assertEqual(image.shape,(128,128,3))
            self.assertEqual(meta["pixel_frame"],"ENCODED_RASTER_UNROTATED")
    def test_16bit(self):
        from sagaastro.photo_input import load_photo
        p=self.root/"sky.png";self.Image.fromarray(self.np.array([[0,1000],[2000,65535]],dtype=self.np.uint16)).save(p)
        image,meta=load_photo(p,black=1000,white=2000)
        self.np.testing.assert_array_equal(image,[[0,0],[255,255]])
        self.assertEqual(meta["conversion"]["source_bits"],16)
        with self.assertRaises(ValueError):load_photo(p,black=0)
    def test_exif_orientation_not_applied(self):
        from sagaastro.photo_input import load_photo
        p=self.root/"rot.jpg";exif=self.Image.Exif();exif[274]=6;exif[36867]="2020:01:01 00:00:00"
        self.Image.new("RGB",(80,40)).save(p,exif=exif)
        image,meta=load_photo(p)
        self.assertEqual(image.shape,(40,80,3))
        self.assertEqual(meta["exif"]["orientation"],6)
        self.assertFalse(meta["exif"]["gps_imported"])
    def test_reject_wrong_suffix_and_alpha(self):
        from sagaastro.photo_input import load_photo
        p=self.root/"fake.jpg";self.Image.fromarray(self.image).save(p,format="PNG")
        with self.assertRaises(ValueError):load_photo(p)
        p=self.root/"alpha.png";self.Image.new("RGBA",(20,20)).save(p)
        with self.assertRaises(ValueError):load_photo(p)
