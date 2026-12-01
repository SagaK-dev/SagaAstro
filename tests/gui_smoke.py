"""Explicit virtual-display smoke; not included in headless unit discovery."""
import tempfile,time,tkinter as tk
from pathlib import Path
from sagaastro.gui import Editor
from sagaastro.history_gui import HistoryWindow
from sagaastro.store import Store

def main():
    with tempfile.TemporaryDirectory() as d:
        root=tk.Tk();root.withdraw()
        try:
            path=Path(d)
            store=Store(path/"db.sqlite3")
            editor=Editor(root,store,None,lambda:None)
            root.update()
            for _ in range(7):editor.move(1);root.update()
            assert editor.step==7
            editor.save();root.update()
            assert len(store.list())==1
            history=HistoryWindow(root,path)
            deadline=time.monotonic()+5
            while history.pending and time.monotonic()<deadline:
                root.update();time.sleep(.02)
            assert not history.pending
            assert history.rows==[]
            history.destroy()
        finally:root.destroy()
    print("GUI_SMOKE_PASS: setup navigation/save and history window on virtual display")

if __name__=="__main__":main()
