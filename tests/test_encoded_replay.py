"""Generated encoded media, not real meteor footage."""
import tempfile,unittest
from pathlib import Path
from importlib.util import find_spec
from sagaastro.observe import observe
from sagaastro.verify import verify_session

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class EncodedReplayTests(unittest.TestCase):
    def test_local_avi_roundtrip(self):
        import cv2,numpy as np
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/"generated.avi"
            writer=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
            if not writer.isOpened():
                writer.release()
                self.skipTest("MJPG encoder unavailable")
            try:
                for i in range(12):
                    image=np.zeros((64,64,3),dtype=np.uint8)
                    if i in (5,6):
                        image[25:28,10+i:30+i]=240
                    writer.write(image)
            finally:
                writer.release()
            result=observe(source,root/"session",pre=1,post=1)
            self.assertEqual(result["processed_frames"],12)
            self.assertGreater(result["pixel_components"],0)
            self.assertEqual(result["source_integrity"],"ENDPOINT_HASH_MATCH")
            self.assertEqual(result["capture"]["queue_drops"],0)
            self.assertEqual(verify_session(root/"session")["status"],"CONSISTENT")
