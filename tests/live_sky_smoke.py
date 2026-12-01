"""Generated recorded video with exact PTS, actual offline predictions and Tk preview."""
import tempfile,time,tkinter as tk,subprocess,json,hashlib
from pathlib import Path
from datetime import datetime,timedelta
from sagaastro.store import Store
from sagaastro.observe import observe,profile_snapshot
from sagaastro.launcher import observation_command
from sagaastro.dashboard_gui import DashboardWindow
from sagaastro.progress import request_stop
from sagaastro.verify import verify_session
from sagaastro.live_preview import read_preview
from sagaastro.video_pts import exact_time
from sagaastro.astronomy import horizontal_to_icrs
from test_live_sky import fixture

def main():
    import cv2,numpy as np
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);source=p/"video.avi";session=p/"session"
        config,snap,obj=fixture(p)
        q=horizontal_to_icrs(120,40,obj["anchor_utc"],35,138,0)
        data=f'id,ra_deg,dec_deg,magnitude\nfixture,{q["ra_deg"]},{q["dec_deg"]},1\n'.encode()
        digest=hashlib.sha256(data).hexdigest()
        (p/"stars.csv").write_bytes(data)
        for name,key in (("manifest.json","sha256"),("labels.json","catalog_sha256")):
            path=p/name;r=json.loads(path.read_text());r[key]=digest;path.write_text(json.dumps(r))
        w=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),10,(128,96))
        assert w.isOpened()
        try:
            for i in range(16):
                a=np.zeros((96,128,3),np.uint8);a[47:50,63:66]=180
                if i==9:a[20:22,15:35]=230
                w.write(a)
        finally:w.release()
        db=p/"db.sqlite3";store=Store(db);store.create("fixture",snap["config"])
        pid=store.list()[0]["id"]
        baseline=p/"baseline"
        observe(source,baseline,snapshot=profile_snapshot(db,pid,1),decoder="pyav",archive_policy="deferred")
        cmd=observation_command(source,session,db,pid,1,preview=False,progress=True,dashboard=True,decoder="pyav",sky_config=config,archive_policy="deferred")
        child=subprocess.Popen(cmd,shell=False);root=tk.Tk();root.withdraw()
        try:
            win=DashboardWindow(root,session,child,lambda:request_stop(session))
            deadline=time.monotonic()+60
            while (child.poll() is None or win.timer is not None) and time.monotonic()<deadline:
                root.update();time.sleep(.025)
            assert child.poll()==0,child.poll()
            assert win.image is not None,win.warning.get()
            assert "PREDICTED_FIXED_PRIOR_NOT_CALIBRATED" in win.telemetry.get(),win.telemetry.get()
            r,jpeg=read_preview(session);assert r["index"]==15
            sky=r["sky"];assert sky["status"]=="PREDICTED_FIXED_PRIOR_NOT_CALIBRATED",sky
            assert sky["time_basis"]==obj["time_basis"]
            expected=datetime.fromisoformat(obj["anchor_utc"].replace("Z","+00:00"))+timedelta(microseconds=round(exact_time(r["presentation_timestamp"])*1_000_000))
            assert sky["frame_utc"]==expected.isoformat()
            star=next(s for s in sky["visible_preview"] if s["id"]=="fixture")
            assert star["name"]=="Fixture"
            assert abs(star["pixel_xy"][0]-64)<.1 and abs(star["pixel_xy"][1]-48)<.1,star
            assert 0<=sky["cache_age_s"]<=2
            assert verify_session(session)["status"]=="CONSISTENT"
            def semantic(path):
                return [(r["index"],r["detection"],r["tracking"],r["presentation_timestamp"]) for line in (path/"analysis.jsonl").read_text().splitlines() if (r:=json.loads(line))["type"]=="frame"]
            assert semantic(session)==semantic(baseline)
            def pngs(path):
                return sorted(hashlib.sha256(f.read_bytes()).hexdigest() for f in (path/"events").glob("*/*.png"))
            assert pngs(session)==pngs(baseline) and pngs(session)
            provenance=json.loads((session/"session.json").read_text())["dashboard_preview"]["sky"]
            assert provenance["catalog"]["sha256"]==digest
            assert provenance["configuration_sha256"]==hashlib.sha256(config.read_bytes()).hexdigest()
            win.show_sky();root.update()
            entries=[win.sky_table.item(i,"values") for i in win.sky_table.get_children()]
            assert any(row[0]=="Fixture" and row[1]=="fixture" for row in entries),entries
            assert "not" in win.sky_window.title().lower()
            win.close()
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=10)
            root.destroy()
    print("LIVE_SKY_GUI_SMOKE_PASS")
if __name__=="__main__":main()
