"""Annotated variable-time Matroska export on an exact millisecond PTS grid."""
from pathlib import Path
from fractions import Fraction
from .video_overlay import digest,rows,annotate
from .video_pts import exact_time,capture_for,timestamp
from .video_input import video_path,frame_range
from .verify import verify_session,_json,_regular,strict_json
from .events import write_json
import json

GRID=Fraction(1,1000)
MAX_BYTES=1024**3

def prepare(source,session,start,end,event_id):
    root=Path(session).resolve(strict=True);source=video_path(source)
    if verify_session(root)["status"]!="CONSISTENT":raise ValueError("session consistency failed")
    config=_json(root/"session.json");summary=_json(root/"summary.json")
    if config["source_kind"]!="recorded" or (config.get("recorded_input") or {}).get("decoder")!="pyav" or summary["source_integrity"]!="ENDPOINT_HASH_MATCH":
        raise ValueError("PyAV recorded session required")
    source_hash=digest(source);log=root/"analysis.jsonl";log_hash=digest(log)
    if source_hash!=config["source_sha256_at_start"] or source_hash!=summary["source_sha256_at_end"]:raise ValueError("source hash mismatch")
    rr=summary["recorded_range"];first,last=rr["first_source_frame"],rr["last_source_frame"]
    if first is None or last is None:raise ValueError("no analyzed frames")
    if event_id is not None:
        if start is not None or end is not None:raise ValueError("event and range mutually exclusive")
        from .video_report import event_index
        events=[e for e in event_index(root)["events"] if e["event_id"]==event_id]
        if len(events)!=1 or events[0]["first_saved_source_frame"] is None or events[0]["last_saved_source_frame"] is None:raise ValueError("event has no saved range")
        start,end=events[0]["first_saved_source_frame"],events[0]["last_saved_source_frame"]+1
    start,end=frame_range(first if start is None else start,last+1 if end is None else end)
    if not first<=start<end<=last+1 or not 2<=end-start<=3600 or end>100000:raise ValueError("VFR range requires 2–3600 analyzed frames, source end <=100000")
    mapping=[];origin=None;previous=None
    for r in rows(log):
        idx=r["source_frame_index"]
        if idx<start:continue
        if idx>=end:break
        t=exact_time(r["presentation_timestamp"])
        if t is None or (previous is not None and t<=previous):raise ValueError("missing or non-increasing source PTS")
        if idx!=start+len(mapping):raise ValueError("noncontiguous analysis range")
        if origin is None:origin=t
        ticks=(t-origin)/GRID
        if ticks.denominator!=1 or ticks>86_400_000:raise ValueError("relative PTS not representable on 1 ms grid or exceeds 24 hours")
        mapping.append(dict(output_index=len(mapping),source_frame_index=idx,analysis_index=r["index"],
            source_presentation_timestamp=r["presentation_timestamp"],output_presentation_timestamp=timestamp(int(ticks),GRID)))
        previous=t
    if len(mapping)!=end-start:raise ValueError("incomplete analysis range")
    return source,root,source_hash,log_hash,start,end,mapping

def check_decode(path,mapping,shape):
    import av
    with av.open(str(path),mode="r") as c:
        if len(c.streams.video)!=1 or len(c.streams.audio)!=0:raise ValueError("unexpected output streams")
        count=0
        for f in c.decode(c.streams.video[0]):
            if count>=len(mapping) or [f.height,f.width]!=shape or exact_time(timestamp(f.pts,f.time_base))!=exact_time(mapping[count]["output_presentation_timestamp"]):
                raise ValueError("output decoded PTS/geometry mismatch")
            count+=1
        if count!=len(mapping):raise ValueError("output decoded count mismatch")
    return count

def export_vfr(source,session,destination,*,start=None,end=None,event_id=None):
    import av
    source,root,source_hash,log_hash,start,end,mapping=prepare(source,session,start,end,event_id)
    target=Path(destination).resolve()
    if target==root or root in target.parents or target==source:raise ValueError("export outside original session")
    target.mkdir(parents=True,exist_ok=False)
    video=target/"annotated.mkv";mapfile=target/"frames.jsonl";geometry=None
    with capture_for(source,"pyav") as capture,av.open(str(video),mode="w",format="matroska") as output:
        stream=None;current=None
        for r in rows(root/"analysis.jsonl"):
            idx=r["source_frame_index"]
            if idx<start:continue
            if idx>=end:break
            while current is None or current.source_frame_index<idx:
                current=capture.read()
                if current is None:raise ValueError("source decode ended early")
            if current.source_frame_index!=idx or current.presentation_timestamp!=r["presentation_timestamp"]:raise ValueError("source PTS mismatch")
            m=mapping[idx-start]
            if m["source_presentation_timestamp"]!=r["presentation_timestamp"]:raise ValueError("analysis changed during export")
            image=annotate(current.image,r);h,w=image.shape[:2]
            if stream is None:
                geometry=[h,w]
                stream=output.add_stream("ffv1",rate=25)
                stream.width=w;stream.height=h;stream.pix_fmt="bgr0"
                stream.time_base=GRID;stream.codec_context.time_base=GRID
            if geometry!=[h,w]:raise ValueError("variable geometry unsupported")
            f=av.VideoFrame.from_ndarray(image,format="bgr24")
            f.pts=m["output_presentation_timestamp"]["pts"];f.time_base=GRID
            for packet in stream.encode(f):output.mux(packet)
            if video.exists() and video.stat().st_size>MAX_BYTES:raise ValueError("output exceeds byte limit")
        if stream is None:raise ValueError("no output frames")
        for packet in stream.encode():output.mux(packet)
    if video.stat().st_size>MAX_BYTES:raise ValueError("output exceeds byte limit")
    count=check_decode(video,mapping,geometry)
    if digest(source)!=source_hash or digest(root/"analysis.jsonl")!=log_hash:raise ValueError("source or analysis changed")
    with mapfile.open("x",encoding="utf-8") as f:
        for m in mapping:f.write(json.dumps(m,allow_nan=False)+"\n")
    result=dict(format_version=1,source_sha256=source_hash,analysis_sha256=log_hash,start_frame=start,end_frame_exclusive=end,
        event_id=event_id,output_frames=count,shape_hw=geometry,codec="FFV1",container="MATROSKA",timing="EXACT_RELATIVE_PRESENTATION_PTS_1MS_GRID",
        last_frame_duration="NOT_VERIFIED",audio="NOT_INCLUDED",capture_utc=None,scientific_validity="NOT_ESTABLISHED",
        outputs={p.name:dict(bytes=p.stat().st_size,sha256=digest(p)) for p in (video,mapfile)})
    write_json(target/"export-report.json",result)
    return result

def verify_vfr(directory,source,session):
    root=Path(directory)
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe output directory")
        r=_json(root/"export-report.json")
        if r["format_version"]!=1 or r["timing"]!="EXACT_RELATIVE_PRESENTATION_PTS_1MS_GRID" or set(r["outputs"])!={"annotated.mkv","frames.jsonl"}:raise ValueError("invalid VFR report")
        event=r["event_id"]
        _,_,sh,lh,start,end,mapping=prepare(source,session,None if event else r["start_frame"],None if event else r["end_frame_exclusive"],event)
        if (sh,lh,start,end,len(mapping))!=(r["source_sha256"],r["analysis_sha256"],r["start_frame"],r["end_frame_exclusive"],r["output_frames"]):raise ValueError("source/range binding mismatch")
        for name,meta in r["outputs"].items():
            p=_regular(root/name)
            if p.stat().st_size!=meta["bytes"] or digest(p)!=meta["sha256"]:raise ValueError("output byte mismatch")
        with _regular(root/"frames.jsonl").open("rb") as f:
            for m in mapping:
                line=f.readline(65537)
                if not line or len(line)>65536 or strict_json(line)!=m:raise ValueError("mapping mismatch")
            if f.read(1):raise ValueError("extra mapping rows")
        check_decode(root/"annotated.mkv",mapping,r["shape_hw"])
        return dict(status="CONSISTENT",output_pts_rechecked=True,scientific_validity="NOT_ESTABLISHED")
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,ImportError) as e:return dict(status="INCONSISTENT",error=str(e))

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","session","destination"):p.add_argument(name,type=Path)
    p.add_argument("--start-frame",type=int);p.add_argument("--end-frame",type=int);p.add_argument("--event");p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    try:
        r=verify_vfr(a.destination,a.source,a.session) if a.verify else export_vfr(a.source,a.session,a.destination,start=a.start_frame,end=a.end_frame,event_id=a.event)
        print(json.dumps(r,indent=2));return 2 if r.get("status")=="INCONSISTENT" else 0
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,ImportError) as e:p.exit(1,f"VFR export failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
