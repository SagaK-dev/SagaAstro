import tempfile,time,tkinter as tk,json,math
from pathlib import Path
from test_target_search import fixture,L1,L2
from sagaastro.discovery_gui import DiscoveryWindow

def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);cfg,_=fixture(p,"SATELLITE");obj=json.loads(cfg.read_text())
        lp=p/"labels.json";labels=json.loads(lp.read_text());labels["segments"]=[dict(name="Fixture Pattern",a="0",b="1")];lp.write_text(json.dumps(labels))
        sp=p/"sats.json";sp.write_text(json.dumps([dict(name="ISS fixture",line1=L1,line2=L2,source="fixture")]))
        root=tk.Tk();root.withdraw()
        try:
            w=DiscoveryWindow(root);w.photos=[p/"input-0.png",p/"input-1.png"]
            for k,v in dict(catalog=p/"stars.csv",manifest=p/"manifest.json",labels=lp,satellites=sp,latitude=obj["site"]["latitude_deg"],longitude=obj["site"]["longitude_deg"],
                height=0,start=obj["photos"][0]["utc_mid"],end=obj["photos"][1]["utc_mid"],fov=math.degrees(2*math.atan(300/400))).items():w.vars[k].set(str(v))
            w.start();deadline=time.monotonic()+90
            while w.pending and time.monotonic()<deadline:root.update();time.sleep(.025)
            assert not w.pending and len(w.frames)==2,w.status.get()
            assert all(r["status"]=="CANDIDATE_LIST_AVAILABLE" for _,r in w.frames)
            w.filter.set("CONSTELLATION");w.populate()
            assert w.table.get_children()
            w.table.selection_set(w.table.get_children()[0]);w.render();assert w.preview is not None and w.selected()
            w.clear();assert not w.selected()
            w.frame_box.current(1);w.populate();assert w.current()[1]["source"]=="input-1.png"
            w.close()
        finally:root.destroy()
    print("DISCOVERY_GUI_SMOKE_PASS")
if __name__=="__main__":main()
