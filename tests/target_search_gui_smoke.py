import tempfile,time,tkinter as tk
from pathlib import Path
from test_target_search import fixture
from sagaastro.target_search_gui import TargetSearchWindow
from sagaastro.events import write_json

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);config,_=fixture(root,"SATELLITE");window=tk.Tk();window.withdraw()
        try:
            dialog=TargetSearchWindow(window);dialog.config.set(str(config));dialog.output.set(str(root));dialog.start()
            deadline=time.monotonic()+90
            while dialog.pending and time.monotonic()<deadline:window.update();time.sleep(.03)
            assert not dialog.pending and "CONSISTENT" in dialog.status.get(),dialog.status.get()
            assert len(dialog.table.get_children())==4 and dialog.preview is not None
            r=dialog.report
            assert [t["candidate_count"] for t in r["target_summary"]]==[2,2]
            write_json(Path("target-search-smoke-report.json"),dict(status="PASS",fixture="SYNTHETIC_NOT_ACTUAL_SKY",report=r))
            dialog.close()
        finally:window.destroy()
    print("TARGET_SEARCH_GUI_SMOKE_PASS")
if __name__=="__main__":main()
