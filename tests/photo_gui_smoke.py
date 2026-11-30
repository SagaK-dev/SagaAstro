"""Actual photo GUI worker/preview on virtual display."""
import tempfile,time,tkinter as tk
from pathlib import Path
from PIL import Image
from sagaastro.photo_gui import PhotoWindow

def main():
    with tempfile.TemporaryDirectory() as d:
        root=tk.Tk();root.withdraw()
        try:
            p=Path(d);source=p/"sky.png";Image.new("RGB",(128,128),(0,0,0)).save(source)
            win=PhotoWindow(root)
            win.source.set(str(source));win.output.set(str(p))
            win.start()
            deadline=time.monotonic()+15
            while win.pending and time.monotonic()<deadline:
                root.update();time.sleep(.03)
            assert not win.pending
            assert "CONSISTENT" in win.status.get(),win.status.get()
            assert win.preview is not None
            assert len(list(p.glob("photo-*/photo-report.json")))==1
            win.destroy()
        finally:root.destroy()
    print("PHOTO_GUI_SMOKE_PASS")
if __name__=="__main__":main()
