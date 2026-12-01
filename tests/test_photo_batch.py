import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo_batch import run_batch

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class BatchPhotoTests(unittest.TestCase):
    def test_continue_after_bad_photo(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name in ("a.png","b.jpg"):Image.new("L",(64,64),10).save(p/name)
            r=run_batch([p/"a.png",p/"missing.jpg",p/"b.jpg"],p/"out")
            self.assertEqual([x["status"] for x in r["results"]],["CONSISTENT","FAILED","CONSISTENT"])
            self.assertEqual(r["successful"],2)
            with self.assertRaises(FileExistsError):run_batch([p/"a.png"],p/"out")
    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaises(ValueError):run_batch([p/"a.png",p/"a.png"],p/"out")
            self.assertFalse((p/"out").exists())
