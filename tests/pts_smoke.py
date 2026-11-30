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
        rows[0]["presentation_timestamp"]["pts"]+=1
        (s/"analysis.jsonl").write_text("\n".join(json.dumps(r) for r in rows)+"\n")
        assert verify_session(s)["status"]=="INCONSISTENT"
    print("VFR_PTS_SMOKE_PASS")
if __name__=="__main__":main()
