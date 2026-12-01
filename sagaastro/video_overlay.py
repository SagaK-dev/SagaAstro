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

def export_overlay(source,session,destination,*,start=None,end=None,fps=None,event_id=None):
    if event_id is not None and (start is not None or end is not None):raise ValueError('event and explicit range are mutually exclusive')
    import cv2,numpy as np
    source=video_path(source);root=Path(session).resolve(strict=True);target=Path(destination).resolve()
    if target==root or root in target.parents or target==source:raise ValueError("export outside source session")
    if verify_session(root)["status"]!="CONSISTENT":raise ValueError("session integrity failed")
    config=_json(root/"session.json");summary=_json(root/"summary.json")
    if config["source_kind"]!="recorded" or summary.get("source_integrity")!="ENDPOINT_HASH_MATCH":
        raise ValueError("recorded session with matching source endpoints required")
    expected=config["source_sha256_at_start"]
    if digest(source)!=expected or summary["source_sha256_at_end"]!=expected:raise ValueError("source hash mismatch")
    from .video_pts import capture_for
    decoder=(config.get("recorded_input") or {}).get("decoder","opencv")
    log=root/"analysis.jsonl";log_hash=digest(log)
    rr=summary["recorded_range"]
    first,last=rr["first_source_frame"],rr["last_source_frame"]
    if first is None or last is None:raise ValueError("no processed frames")
    event=None
    if event_id is not None:
        from .video_report import event_index
        matches=[e for e in event_index(root)["events"] if e["event_id"]==event_id]
        if len(matches)!=1:raise ValueError("event ID not found")
        event=matches[0]
        start=event["first_saved_source_frame"];last_saved=event["last_saved_source_frame"]
        if start is None or last_saved is None:raise ValueError("event has no saved source range")
        end=last_saved+1
    start,end=frame_range(first if start is None else start,last+1 if end is None else end)
    if start<first or end>last+1 or end-start>3600 or end>100000:
        raise ValueError("export range outside analyzed frames or budget (3600 output / 100000 decoded)")
    if fps is not None and (type(fps) not in (int,float) or not isfinite(fps) or not 1<=fps<=120):raise ValueError("invalid output FPS")
    if target.exists():raise FileExistsError(target)
    target.mkdir(parents=True,exist_ok=False)
    video=target/"annotated.avi";mapping=target/"frames.jsonl";writer=None;count=0
    try:
        with capture_for(source,decoder) as capture,mapping.open("x",encoding="utf-8") as out:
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
                if decoder=="pyav" and current.presentation_timestamp!=row["presentation_timestamp"]:raise ValueError("redecoded source PTS mismatch")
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
        event=event,source_decoder=decoder,
        width=geometry[0],height=geometry[1],output_fps=rate,fps_source="CALLER_SUPPLIED" if fps is not None else "BACKEND_NOMINAL_UNVERIFIED",
        codec="MJPEG",container="AVI",timing="CONSTANT_RATE_DIAGNOSTIC_NOT_SOURCE_PTS",
        audio="NOT_INCLUDED",redecoded_pixel_identity="NOT_ESTABLISHED",
        outputs={p.name:dict(bytes=p.stat().st_size,sha256=digest(p)) for p in (video,mapping)},
        scientific_validity="NOT_ESTABLISHED")
    write_json(target/"export-report.json",report)
    return report

def verify_export(directory,source,session):
    root=Path(directory)
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe export root")
        report=_json(root/"export-report.json")
        if report["format_version"]!=1 or set(report["outputs"])!={"annotated.avi","frames.jsonl"}:raise ValueError("invalid export report")
        if verify_session(session)["status"]!="CONSISTENT":raise ValueError("session integrity failed")
        session=Path(session)
        config=_json(session/"session.json");summary=_json(session/"summary.json")
        if config["source_kind"]!="recorded" or summary["source_integrity"]!="ENDPOINT_HASH_MATCH":raise ValueError("recorded session required")
        if digest(video_path(source))!=report["source_sha256"] or config["source_sha256_at_start"]!=report["source_sha256"] or summary["source_sha256_at_end"]!=report["source_sha256"] or digest(session/"analysis.jsonl")!=report["analysis_sha256"]:
            raise ValueError("export source or analysis binding mismatch")
        for name,meta in report["outputs"].items():
            path=_regular(root/name)
            if path.stat().st_size!=meta["bytes"] or digest(path)!=meta["sha256"]:raise ValueError("export output mismatch: "+name)
        start,end=frame_range(report["start_frame"],report["end_frame_exclusive"])
        count=end-start;rr=summary["recorded_range"];rate=report["output_fps"]
        if not rr["first_source_frame"]<=start<end<=rr["last_source_frame"]+1 or not 1<=count<=3600 or report["output_frames"]!=count or report["decoded_output_frames"]!=count or not isfinite(rate) or not 1<=rate<=120:
            raise ValueError("invalid export range, count or FPS")
        if report.get("event") is not None:
            from .video_report import event_index
            matches=[e for e in event_index(session)["events"] if e["event_id"]==report["event"]["event_id"]]
            recorded_event=dict(report["event"])
            if "trigger_presentation_timestamp" not in recorded_event:recorded_event["trigger_presentation_timestamp"]=None
            if matches!=[recorded_event] or start!=matches[0]["first_saved_source_frame"] or end!=matches[0]["last_saved_source_frame"]+1:
                raise ValueError("event range mismatch")
        selected=(r for r in rows(session/"analysis.jsonl") if start<=r["source_frame_index"]<end)
        with _regular(root/"frames.jsonl").open("rb") as f:
            for i in range(count):
                line=f.readline(65537)
                if not line or len(line)>65536:raise ValueError("invalid mapping row")
                row=strict_json(line);a=next(selected,None)
                expected=dict(output_index=i,source_frame_index=start+i,analysis_index=a["index"],
                    source_media_position_ms=a.get("media_position_ms"),output_nominal_position_ms=i*1000/rate) if a is not None else None
                if row!=expected or a["source_frame_index"]!=start+i:raise ValueError("mapping mismatch")
            if f.read(1) or next(selected,None) is not None:raise ValueError("unexpected mapping rows")
        return dict(status="CONSISTENT",source_checked=True,analysis_checked=True,output_bytes_checked=True,
                    output_decode_rechecked=False,scientific_validity="NOT_ESTABLISHED")
    except (OSError,ValueError,TypeError,KeyError,RuntimeError) as e:return dict(status="INCONSISTENT",error=str(e))

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("source","session","destination"):p.add_argument(key,type=Path)
    p.add_argument("--start-frame",type=int);p.add_argument("--end-frame",type=int);p.add_argument("--fps",type=float)
    p.add_argument("--event",help="event ID from video_report; exports saved source range")
    p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    try:
        if a.verify:
            r=verify_export(a.destination,a.source,a.session);print(json.dumps(r,indent=2))
            return 0 if r["status"]=="CONSISTENT" else 2
        r=export_overlay(a.source,a.session,a.destination,start=a.start_frame,end=a.end_frame,fps=a.fps,event_id=a.event)
        print(json.dumps(r,indent=2))
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,ImportError) as e:p.exit(1,f"Video export failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
