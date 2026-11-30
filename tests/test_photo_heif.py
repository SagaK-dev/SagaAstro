import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo_input import load_photo
from sagaastro.photo import analyze_photo,verify_photo
from sagaastro.photo_sky import identify

@unittest.skipUnless(all(find_spec(x) for x in ("pillow_heif","cv2","numpy","PIL")),"optional HEIF dependencies absent")
class HeifTests(unittest.TestCase):
    def test_encoded_heic(self):
        from PIL import Image
        import pillow_heif
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source=p/"sky.heic"
            pillow_heif.from_pillow(Image.new("RGB",(80,48),(10,20,30))).save(source,quality=90)
            original=source.read_bytes()
            image,meta=load_photo(source)
            self.assertEqual(image.shape,(48,80,3))
            self.assertEqual(meta["geometry_status"],"PIXEL_ONLY_NO_ASTROMETRY")
            self.assertFalse(meta["gps_imported"])
            self.assertGreater(int(image[10,10,0]),int(image[10,10,2]))
            r=analyze_photo(source,p/"out")
            self.assertEqual(r["source"]["format"],"HEIF")
            self.assertEqual(verify_photo(p/"out",source)["status"],"CONSISTENT")
            self.assertEqual(source.read_bytes(),original)
            with self.assertRaises(ValueError):identify(image,meta,{},None,None,None,None)
            with self.assertRaises(ValueError):load_photo(source,black=0,white=1)
