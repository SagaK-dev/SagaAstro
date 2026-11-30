import unittest,tempfile
from importlib.util import find_spec
from pathlib import Path
from sagaastro.raw_photo import bin_bayer

@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class BayerTests(unittest.TestCase):
    def test_levels_and_odd_crop(self):
        import numpy as np
        a=np.array([[100,200,100],[300,400,100],[100,100,100]],np.uint16)
        out,r=bin_bayer(a,[[0,1],[2,3]],[0,100,200,300],[200,300,400,500])
        self.assertEqual(out.tolist(),[[128]])
        self.assertEqual((r["discarded_right"],r["discarded_bottom"]),(1,1))
        with self.assertRaises(ValueError):bin_bayer(a,[[0,1],[2,3]],[0]*4,[0]*4)

@unittest.skipUnless(all(find_spec(x) for x in ("rawpy","tifffile","numpy","cv2","PIL")),"RAW fixture dependencies absent")
class RawTests(unittest.TestCase):
    def test_generated_dng(self):
        import numpy as np,tifffile
        from sagaastro.photo import analyze_photo,verify_photo
        from sagaastro.photo_input import load_photo
        from sagaastro.photo_sky import identify
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"fixture.dng"
            a=np.full((256,256),128,np.uint16);a[80:86,60:66]=3000;a[160:162,40:200]=3500
            # Uncompressed 16-bit CFA DNG with explicit RGB Bayer tags.
            tifffile.imwrite(p,a,photometric=32803,metadata=None,extratags=[
                (50706,"B",4,(1,4,0,0),False),(50707,"B",4,(1,1,0,0),False),
                (50708,"s",0,"SagaAstro Synthetic",False),
                (33421,"H",2,(2,2),False),(33422,"B",4,(0,1,1,2),False),
                (50710,"B",3,(0,1,2),False),(50711,"H",1,1,False),
                (50714,"H",1,0,False),(50717,"I",1,4095,False),
                (50721,"2i",9,(1,1,0,1,0,1,0,1,1,1,0,1,0,1,0,1,1,1),False),
                (50778,"H",1,21,False)])
            before=p.read_bytes()
            image,meta=load_photo(p)
            self.assertEqual(image.shape,(128,128))
            self.assertEqual(meta["pixel_frame"],"RAW_BINNED_DECODER_RASTER_UNVERIFIED")
            self.assertGreater(int(image[41,31]),int(image[0,0]))
            r=analyze_photo(p,root/"out")
            self.assertGreaterEqual(len(r["point_sources"]),1)
            self.assertGreaterEqual(len(r["linear_features"]["candidates"]),1)
            self.assertEqual(verify_photo(root/"out",p)["status"],"CONSISTENT")
            self.assertEqual(before,p.read_bytes())
            with self.assertRaises(ValueError):identify(image,meta,{},None,None,None,None)
            with self.assertRaises(ValueError):load_photo(p,native_large=True)
