"""Real encoded synthetic files, not real sky or universal codec support."""
import json,subprocess,tempfile
from pathlib import Path
from hashlib import sha256
import cv2,numpy as np
from sagaastro.video_input import inspect_video
from sagaastro.observe import observe
from sagaastro.verify import verify_session
from sagaastro.video_report import event_index
from sagaastro.events import write_json

FIXTURES=[
    ("h264.mp4","h264",["-c:v","libx264","-pix_fmt","yuv420p"]),
    ("hevc.mov","hevc",["-c:v","libx265","-pix_fmt","yuv420p","-tag:v","hvc1","-x265-params","pools=1:frame-threads=1"]),
    ("vp9.webm","vp9",["-c:v","libvpx-vp9","-pix_fmt","yuv420p"]),
    ("h264.mkv","h264",["-c:v","libx264","-pix_fmt","yuv420p"]),
    ("mjpeg.avi","mjpeg",["-c:v","mjpeg","-pix_fmt","yuvj420p"]),
]
def main():
    data=np.zeros((18,64,64,3),np.uint8)
    data[10,20:23,10:30,:]=230
    results=[]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        for name,expected,args in FIXTURES:
            video=root/name
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","rawvideo","-pix_fmt","bgr24","-s","64x64","-r","10","-i","pipe:0","-an",*args,"-threads","1",str(video)],
                           input=data.tobytes(),check=True,timeout=60)
            probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=codec_name","-of","json",str(video)],timeout=30))
            actual=probe["streams"][0]["codec_name"]
            assert actual==expected,(expected,actual)
            digest=sha256(video.read_bytes()).hexdigest()
            meta=inspect_video(video)
            full=root/(name+"-full")
            all_frames=observe(video,full,archive_policy="deferred",pre=2,post=2)
            assert all_frames["processed_frames"]==18,all_frames
            assert verify_session(full)["status"]=="CONSISTENT"
            target=root/(name+"-range")
            r=observe(video,target,start_frame=3,end_frame=15,archive_policy="deferred",pre=2,post=2)
            assert r["processed_frames"]==12,r
            assert r["recorded_range"]["last_source_frame"]==14
            integrity=verify_session(target)
            assert integrity["status"]=="CONSISTENT",integrity
            index=event_index(target)
            assert any(e["trigger_source_frame"]==10 for e in index["events"]),index
            assert sha256(video.read_bytes()).hexdigest()==digest
            results.append(dict(file=name,codec=actual,source_sha256=digest,properties=meta["properties"],
                                full_decoded_frames=18,range_decoded_frames=12,events=len(index["events"]),
                                trigger_source_frames=[e["trigger_source_frame"] for e in index["events"]],
                                integrity=integrity["status"],status="PASS"))
    report=dict(format_version=1,scope="UBUNTU_SYNTHETIC_ENCODED_CODEC_FIXTURES_ONLY",
                opencv=cv2.__version__,ffmpeg=subprocess.check_output(["ffmpeg","-version"],text=True).splitlines()[0],
                fixtures=results,real_observation="NOT_RUN",scientific_validity="NOT_ESTABLISHED")
    write_json("recorded-codec-report.json",report)
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=="__main__":main()
