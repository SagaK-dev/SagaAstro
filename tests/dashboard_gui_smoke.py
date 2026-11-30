"""Actual child process with a recorded video and virtual-display dashboard."""
import tempfile,time,tkinter as tk,subprocess
from pathlib import Path
from sagaastro.store import Store
from sagaastro.config import defaults
from sagaastro.launcher import observation_command
from sagaastro.dashboard_gui import DashboardWindow
from sagaastro.progress import request_stop
from sagaastro.verify import verify_session
from sagaastro.live_preview import read_preview

def main():
    import cv2,numpy as np
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);source=p/"video.avi";session=p/"session"
        w=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),15,(128,96))
        assert w.isOpened()
        try:
            for i in range(60):
                a=np.zeros((96,128,3),np.uint8)
                if 20<=i<=24:a[30:33,10+i:30+i]=230
                w.write(a)
        finally:w.release()
        db=p/"db.sqlite3";store=Store(db);store.create("fixture",defaults())
        pid=store.list()[0]["id"]
        cmd=observation_command(source,session,db,pid,1,preview=False,progress=True,dashboard=True,night_preview=True,archive_policy="deferred")
        child=subprocess.Popen(cmd,shell=False)
        root=tk.Tk();root.withdraw()
        try:
            win=DashboardWindow(root,session,child,lambda:request_stop(session))
            deadline=time.monotonic()+45
            while (child.poll() is None or win.timer is not None) and time.monotonic()<deadline:
                root.update();time.sleep(.025)
            assert child.poll()==0
            assert win.image is not None,win.warning.get()
            assert win.last_index==59
            assert "60 processed" in win.phase.get(),win.phase.get()
            assert "Final: archived processed 60" in win.telemetry.get(),win.telemetry.get()
            assert verify_session(session)["status"]=="CONSISTENT"
            r,_=read_preview(session);assert r["night"] is True
            win.close()
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=10)
            root.destroy()
    print("DASHBOARD_GUI_SMOKE_PASS")
if __name__=="__main__":main()
