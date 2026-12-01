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
            from sagaastro.photo_series_gui import PhotoSeriesWindow
            import numpy as np,cv2
            a=np.zeros((200,200),np.uint8)
            for x,y in ((20,25),(60,37),(113,24),(166,64),(32,92),(85,83),(133,108),(52,145),(105,162),(172,157),(145,185),(19,172)):
                a[y-1:y+2,x-1:x+2]=180
            b=cv2.warpAffine(a,np.float32([[1,0,5],[0,1,-3]]),(200,200));b[120,80]=100
            Image.fromarray(a).save(p/'a.png');Image.fromarray(b).save(p/'b.png')
            series=PhotoSeriesWindow(root);series.reference.set(str(p/'a.png'));series.set_moving([p/'b.png']);series.output.set(str(p));series.method.set('translation')
            for mode in ('pair','stack'):
                series.mode.set(mode);series.start();deadline=time.monotonic()+15
                while series.pending and time.monotonic()<deadline:root.update();time.sleep(.03)
                assert not series.pending
                assert 'CONSISTENT' in series.status.get(),series.status.get()
                assert series.preview is not None
            series.destroy()
        finally:root.destroy()
    print("PHOTO_GUI_SMOKE_PASS: single photo, pair and stack")
if __name__=="__main__":main()
