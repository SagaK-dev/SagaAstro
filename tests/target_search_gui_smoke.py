import tempfile,time,tkinter as tk
from pathlib import Path
from test_target_search import fixture
from sagaastro.target_search_gui import TargetSearchWindow
from sagaastro.events import write_json

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);config,_=fixture(root,"SATELLITE");window=tk.Tk();window.withdraw()
        try:
            dialog=TargetSearchWindow(window)
            from sagaastro.target_config_gui import TargetConfigWindow,blank_config
            from sagaastro.target_search import read_config
            obj,_=read_config(config)
            from sagaastro.target_model import save_model
            original=__import__("json").loads((root/"model.json").read_text())
            save_model(root/"automatic-model.json",original["camera"])
            for photo in obj["photos"]:photo["model"]="automatic-model.json"
            editor=TargetConfigWindow(dialog,root/"edited.json",dialog.config.set,obj)
            # The actual typed editor can save a complete config without JSON editing.
            assert editor.configuration()==obj
            editor.save();window.update()
            assert Path(dialog.config.get())==root/"edited.json"
            assert read_config(dialog.config.get())[0]==obj
            dialog.output.set(str(root));dialog.start()
            deadline=time.monotonic()+90
            while dialog.pending and time.monotonic()<deadline:window.update();time.sleep(.03)
            assert not dialog.pending and "CONSISTENT" in dialog.status.get(),dialog.status.get()
            assert len(dialog.table.get_children())==4 and dialog.preview is not None
            r=dialog.report
            assert [t["candidate_count"] for t in r["target_summary"]]==[2,2]
            assert all(f["alignment_method"]=="ORIENTATION_FREE_KNOWN_INTRINSICS_V1" for f in r["photos"])
            assert all("WITHHELD_RESIDUAL_GATE_PASS" in dialog.table.item(i,"values") for i in dialog.table.get_children())
            write_json(Path("target-search-smoke-report.json"),dict(status="PASS",fixture="SYNTHETIC_NOT_ACTUAL_SKY",report=r))
            dialog.close()
        finally:window.destroy()
    print("TARGET_SEARCH_GUI_SMOKE_PASS")
if __name__=="__main__":main()
