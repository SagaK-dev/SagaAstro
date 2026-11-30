"""Bounded recorded-session diagnostic video export (CFR MJPEG, no audio)."""
from pathlib import Path
from hashlib import sha256,file_digest
from math import isfinite
import json
from .verify import verify_session,_json,_regular,strict_json,MAX_JSON
from .video_input import video_path,frame_range
from .capture import LocalCapture
from .events import write_json

def digest(path):
    with _regular(Path(path)).open("rb") as f:return file_digest(f,"sha256").hexdigest()

def rows(path):
    with _regular(path).open("rb") as f:
        while True:
            raw=f.readline(MAX_JSON+1)
            if not raw:break
            if len(raw)>MAX_JSON:raise ValueError("analysis row exceeds limit")
            row=strict_json(raw)
            if row["type"]=="frame":yield row

def annotate(image,row):
    import cv2
    h,w=image.shape[:2]
    if list(image.shape)!=row["image_shape"]:raise ValueError("redecoded frame shape mismatch")
    out=image.copy()
    def pixel(p):
        if not isinstance(p,(tuple,list)) or len(p)!=2 or any(type(v) not in (float,int) or not isfinite(v) for v in p):
            raise ValueError("invalid overlay point")
        if not -1<=p[0]<=w or not -1<=p[1]<=h:raise ValueError("overlay point outside raster")
        return min(w-1,max(0,round(p[0]))),min(h-1,max(0,round(p[1])))
    blobs=row["detection"]["blobs"];assignments=row["tracking"]["assignments"]
    if len(blobs)>10000 or len(assignments)>10000:raise ValueError("overlay feature cap")
    for blob in blobs:
        center=pixel([blob["x"],blob["y"]])
        cv2.circle(out,center,6,(0,255,255),1)
        if blob.get("axis_endpoints_xy") is not None:
            a,b=map(pixel,blob["axis_endpoints_xy"])
            cv2.line(out,a,b,(0,255,255),1)
    for a in assignments:
        i,t=a["component"],a["track_id"]
        if type(i) is not int or not 0<=i<len(blobs) or type(t) is not int or t<1:raise ValueError("invalid track assignment")
        blob=blobs[i];x,y=pixel([blob["x"],blob["y"]])
        cv2.putText(out,f"T{t}?",(x,max(10,y-5)),cv2.FONT_HERSHEY_SIMPLEX,.4,(0,255,255),1)
    cv2.putText(out,f"Frame {row['source_frame_index']} / CANDIDATES",(4,14),cv2.FONT_HERSHEY_SIMPLEX,.4,(255,255,255),1)
    return out

def export_overlay(source,session,destination,*,start=None,end=None,fps=None):
    import cv2,numpy as np
    source=video_path(source);root=Path(session).resolve(strict=True);target=Path(destination).resolve()
    if target==root or root in target.parents or target==source:raise ValueError("export outside source session")
    if verify_session(root)["status"]!="CONSISTENT":raise ValueError("session integrity failed")
    config=_json(root/"session.json");summary=_json(root/"summary.json")
    if config["source_kind"]!="recorded" or summary.get("source_integrity")!="ENDPOINT_HASH_MATCH":
        raise ValueError("recorded session with matching source endpoints required")
    expected=config["source_sha256_at_start"]
    if digest(source)!=expected or summary["source_sha256_at_end"]!=expected:raise ValueError("source hash mismatch")
    log=root/"analysis.jsonl";log_hash=digest(log)
    rr=summary["recorded_range"]
    first,last=rr["first_source_frame"],rr["last_source_frame"]
    if first is None or last is None:raise ValueError("no processed frames")
    start,end=frame_range(first if start is None else start,last+1 if end is None else end)
    if start<first or end>last+1 or end-start>3600 or end>100000:
        raise ValueError("export range outside analyzed frames or budget (3600 output / 100000 decoded)")
    if fps is not None and (type(fps) not in (int,float) or not isfinite(fps) or not 1<=fps<=120):raise ValueError("invalid output FPS")
    if target.exists():raise FileExistsError(target)
    target.mkdir(parents=True,exist_ok=False)
    video=target/"annotated.avi";mapping=target/"frames.jsonl";writer=None;count=0
    try:
        with LocalCapture(source) as capture,mapping.open("x",encoding="utf-8") as out:
            nominal=capture.reported_properties()["fps"]
            rate=fps if fps is not None else nominal
            if rate is None or not 1<=rate<=120:raise ValueError("explicit output FPS required")
            current=None;geometry=None
            for row in rows(log):
                idx=row["source_frame_index"]
                if idx<start:continue
                if idx>=end:break
                if idx!=start+count:raise ValueError("noncontiguous requested source frames")
                while current is None or current.source_frame_index<idx:
                    current=capture.read()
                    if current is None:raise ValueError("source decode ended before analyzed range")
                if current.source_frame_index!=idx:raise ValueError("source index mismatch")
                image=current.image
                if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[2]!=3 or not 1<=image.shape[0]*image.shape[1]<=8_294_400:
                    raise ValueError("expected bounded decoded BGR")
                h,w=image.shape[:2]
                if w%2 or h%2:raise ValueError("MJPEG export requires even dimensions")
                if writer is None:
                    geometry=(w,h)
                    writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*"MJPG"),float(rate),geometry)
                    if not writer.isOpened():raise OSError("MJPEG writer unavailable")
                if geometry!=(w,h):raise ValueError("variable frame shape unsupported")
                writer.write(annotate(image,row))
                out.write(json.dumps(dict(output_index=count,source_frame_index=idx,analysis_index=row["index"],
                    source_media_position_ms=row.get("media_position_ms"),output_nominal_position_ms=count*1000/rate),
                    allow_nan=False)+"\n")
                count+=1
                if video.exists() and video.stat().st_size>1024**3:raise ValueError("export byte budget exceeded")
    finally:
        if writer is not None:writer.release()
    if count!=end-start or video.stat().st_size>1024**3:raise ValueError("incomplete or oversized export")
    if digest(source)!=expected or digest(log)!=log_hash:raise ValueError("source or analysis changed during export")
    # Decode produced video: do not trust VideoWriter.write return.
    with LocalCapture(video) as check:
        decoded=0
        while (frame:=check.read()) is not None:
            decoded+=1
            if decoded>count or frame.image.shape[:2]!=(geometry[1],geometry[0]):raise ValueError("export decode geometry/count mismatch")
    if decoded!=count:raise ValueError("export decode count mismatch")
    report=dict(format_version=1,source_sha256=expected,analysis_sha256=log_hash,
        start_frame=start,end_frame_exclusive=end,output_frames=count,decoded_output_frames=decoded,
        width=geometry[0],height=geometry[1],output_fps=rate,fps_source="CALLER_SUPPLIED" if fps is not None else "BACKEND_NOMINAL_UNVERIFIED",
        codec="MJPEG",container="AVI",timing="CONSTANT_RATE_DIAGNOSTIC_NOT_SOURCE_PTS",
        audio="NOT_INCLUDED",redecoded_pixel_identity="NOT_ESTABLISHED",
        outputs={p.name:dict(bytes=p.stat().st_size,sha256=digest(p)) for p in (video,mapping)},
        scientific_validity="NOT_ESTABLISHED")
    write_json(target/"export-report.json",report)
    return report

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("source","session","destination"):p.add_argument(key,type=Path)
    p.add_argument("--start-frame",type=int);p.add_argument("--end-frame",type=int);p.add_argument("--fps",type=float)
    a=p.parse_args()
    try:
        r=export_overlay(a.source,a.session,a.destination,start=a.start_frame,end=a.end_frame,fps=a.fps)
        print(json.dumps(r,indent=2))
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,ImportError) as e:p.exit(1,f"Video export failed: {e}\n")
if __name__=="__main__":main()
