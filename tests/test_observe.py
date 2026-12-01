import json,tempfile,unittest
from pathlib import Path
from importlib.util import find_spec
from sagaastro.capture import Frame
from sagaastro.config import defaults
from sagaastro.store import Store
from sagaastro.observe import observe,profile_snapshot

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class ObserveTests(unittest.TestCase):
    def test_synthetic_session(self):
        import numpy as np
        class Fake:
            def __enter__(self):
                self.i=0
                return self
            def __exit__(self,*args): pass
            def read(self):
                if self.i==9: return None
                i=self.i
                self.i+=1
                image=np.zeros((32,32),dtype=np.uint8)
                if i in (5,6): image[15,8+i:16+i]=220
                return Frame(i,image,"test",i,float(i)*33)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            store=Store(root/"profiles.sqlite3")
            profile=store.create("test")
            snap=profile_snapshot(store.path,profile)
            c=defaults()
            c["site"]["latitude_deg"]=35
            store.update(profile,c,1)
            result=observe("synthetic",root/"session",snapshot=snap,pre=1,post=1,capture_factory=Fake)
            self.assertEqual(result["processed_frames"],9)
            self.assertEqual(result["pixel_components"],2)
            self.assertEqual(result["archive"]["events"],1)
            session=json.loads((root/"session/session.json").read_text())
            self.assertEqual(session["profile_snapshot"]["revision"],1)
            self.assertIsNone(session["profile_snapshot"]["config"]["site"]["latitude_deg"])
            paths=list((root/"session/events").glob("*/manifest.json"))
            self.assertEqual(len(paths),1)
            m=json.loads(paths[0].read_text())
            self.assertEqual([r["frame"] for r in m["frames"]],[4,5,6,7])
            self.assertEqual(m["classification"],"NOT_ESTABLISHED")
            from sagaastro.verify import verify_session
            self.assertEqual(verify_session(root/"session")["status"],"CONSISTENT")
            png=paths[0].parent/m["frames"][0]["file"]
            png.write_bytes(b"changed")
            self.assertEqual(verify_session(root/"session")["status"],"INCONSISTENT")
