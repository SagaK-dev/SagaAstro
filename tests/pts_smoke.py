"""Actual VFR H264 fixture, independent ffprobe presentation timestamps."""
import tempfile,subprocess,json
from pathlib import Path
from fractions import Fraction
from sagaastro.observe import observe
from sagaastro.verify import verify_session
from sagaastro.video_pts import exact_time
from sagaastro.events import write_json

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);video=root/"vfr.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=128x96:rate=25",
            "-frames:v","12","-vf","setpts='N*2+floor(N/3)*3'","-fps_mode","vfr","-c:v","libx264","-pix_fmt","yuv420p",str(video)],check=True,timeout=60)
        probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_frames","-show_streams","-show_entries","frame=pts:stream=time_base","-of","json",str(video)],timeout=30))
        base=Fraction(probe["streams"][0]["time_base"]);expected=[int(f["pts"])*base for f in probe["frames"]]
        assert len(expected)==12 and len(set(b-a for a,b in zip(expected,expected[1:])))>1,expected
        s=root/"session";result=observe(video,s,decoder="pyav",start_frame=2,end_frame=11,archive_policy="deferred")
        rows=[json.loads(x) for x in (s/"analysis.jsonl").read_text().splitlines()]
        actual=[exact_time(r["presentation_timestamp"]) for r in rows if r["type"]=="frame"]
        assert actual==expected[2:11],(actual,expected)
        assert result["recorded_range"]["presentation_timing"]["status"]=="VARIABLE_PTS_INTERVALS",result
        assert verify_session(s)["status"]=="CONSISTENT"
        from sagaastro.history import reanalyze
        replay=root/"replay";reanalyze(s,video,replay)
        assert json.loads((replay/"session.json").read_text())["recorded_input"]["decoder"]=="pyav"
        assert verify_session(replay)["status"]=="CONSISTENT"
        from sagaastro.video_vfr import export_vfr,verify_vfr
        vfr=root/"vfr-out";export=export_vfr(video,s,vfr,start=3,end=10)
        assert export["output_frames"]==7
        assert verify_vfr(vfr,video,s)["status"]=="CONSISTENT"
        op=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_frames","-show_streams","-show_entries","frame=pts:stream=time_base","-of","json",str(vfr/"annotated.mkv")],timeout=30))
        ob=Fraction(op["streams"][0]["time_base"]);outpts=[int(f["pts"])*ob for f in op["frames"]]
        assert outpts==[t-expected[3] for t in expected[3:10]],outpts
        from sagaastro.video_overlay import export_overlay,verify_export
        cfr=root/"cfr";export_overlay(video,s,cfr,start=3,end=10,fps=25)
        assert verify_export(cfr,video,s)["status"]=="CONSISTENT"
        write_json(Path("pts-smoke-report.json"),dict(frame_count=len(expected),selected_count=len(actual),
            expected_seconds=[str(t) for t in expected[2:11]],actual_seconds=[str(t) for t in actual],
            status="PASS",vfr_output_seconds=[str(t) for t in outpts],vfr_output_count=len(outpts),presentation_timing=result["recorded_range"]["presentation_timing"],
            exposure_time="NOT_ESTABLISHED"))
        # Run actual export GUI against the recorded PTS session on Xvfb.
        import tkinter as tk,time
        from sagaastro.video_export_gui import VideoExportWindow
        window=tk.Tk();window.withdraw()
        try:
            dialog=VideoExportWindow(window);dialog.source.set(str(video));dialog.session.set(str(s));dialog.output.set(str(root));dialog.mode.set("VFR MKV")
            dialog.start_frame.set("3");dialog.end_frame.set("10");dialog.start();deadline=time.monotonic()+30
            while dialog.pending and time.monotonic()<deadline:window.update();time.sleep(.03)
            assert not dialog.pending and "CONSISTENT" in dialog.status.get(),dialog.status.get()
            dialog.destroy()
        finally:window.destroy()
        print("VFR_GUI_EXPORT_SMOKE_PASS")
        # Dedicated source with a deterministic transient ensures evidence PTS exists.
        import cv2,numpy as np
        fixture=root/"event.avi";writer=cv2.VideoWriter(str(fixture),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
        assert writer.isOpened()
        try:
            for i in range(15):
                img=np.zeros((64,64,3),np.uint8)
                if i==8:img[20:23,10:30]=230
                writer.write(img)
        finally:writer.release()
        event_session=root/"event-session";observe(fixture,event_session,decoder="pyav",pre=2,post=2,archive_policy="deferred")
        assert verify_session(event_session)["status"]=="CONSISTENT"
        manifests=list((event_session/"events").glob("*/manifest.json"));assert len(manifests)==1
        mf=manifests[0];obj=json.loads(mf.read_text());meta=obj["frames"][0]["metadata"]
        meta["presentation_timestamp"]["pts"]+=1
        from sagaastro.video_pts import milliseconds
        meta["media_position_ms"]=milliseconds(meta["presentation_timestamp"])
        mf.write_text(json.dumps(obj));assert verify_session(event_session)["status"]=="INCONSISTENT"
        rows[0]["presentation_timestamp"]["pts"]+=1
        (s/"analysis.jsonl").write_text("\n".join(json.dumps(r) for r in rows)+"\n")
        assert verify_session(s)["status"]=="INCONSISTENT"
    print("VFR_PTS_SMOKE_PASS")
if __name__=="__main__":main()
