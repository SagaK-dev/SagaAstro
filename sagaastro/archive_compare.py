"""Exact evidence comparison from one decoded-video input, not a scientific test."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from hashlib import sha256,file_digest
from .events import write_json

def semantic_records(root):
    """Ignore host clocks and random event IDs, preserve detection/tracking."""
    with (root/"analysis.jsonl").open(encoding="utf-8") as f:
        rows=[]
        for line in f:
            row=json.loads(line)
            if row["type"]=="frame":
                row={k:row[k] for k in ("type","index","generation","discontinuity","image_shape","detection","tracking")}
            rows.append(row)
    events=[]
    for path in (root/"events").glob("*/manifest.json"):
        m=json.loads(path.read_text(encoding="utf-8"))
        m.pop("event_id")
        for f in m["frames"]:
            f.pop("metadata")
        events.append(m)
    events.sort(key=lambda m:m["trigger_frame"])
    return rows,events

def compare_archive(*,width=640,height=480,frames=120,pattern="sparse",repeats=2,encode_workers=1):
    import cv2,numpy as np
    from .observe import observe
    from .verify import verify_session
    from statistics import median
    if any(type(v) is not int for v in (width,height,frames,repeats)) or not 32<=width<=1920 or not 32<=height<=1080 or width%2 or height%2 or not 16<=frames<=300 or not 1<=repeats<=3:
        raise ValueError("invalid benchmark limits")
    if type(encode_workers) is not int or not 1<=encode_workers<=4:raise ValueError("invalid workers")
    if pattern not in ("sparse","dense","quiet"):raise ValueError("invalid pattern")
    with TemporaryDirectory() as d:
        root=Path(d);source=root/"source.avi"
        writer=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),30,(width,height))
        if not writer.isOpened():
            writer.release();raise RuntimeError("MJPG encoder unavailable")
        rng=np.random.default_rng(42)
        bg=rng.integers(0,15,size=(height,width),dtype=np.uint8)
        try:
            for i in range(frames):
                image=bg.copy()
                if i>=5 and ((pattern=="sparse" and i%60 in (10,11)) or (pattern=="dense" and i%10<3)):
                    x=(i*4)%(width-20)
                    image[height//2:height//2+2,x:x+15]=230
                writer.write(cv2.cvtColor(image,cv2.COLOR_GRAY2BGR))
        finally:writer.release()
        with source.open("rb") as f:source_hash=file_digest(f,"sha256").hexdigest()
        reports={"eager":[],"deferred":[]}
        baseline=None
        for repeat in range(repeats):
            order=("eager","deferred") if repeat%2==0 else ("deferred","eager")
            for mode in order:
                target=root/f"{mode}-{repeat}"
                t=perf_counter()
                r=observe(source,target,pre=2,post=2,archive_policy=mode,session_bytes=256*1024*1024,
                          encode_workers=encode_workers if mode=="deferred" else 1)
                elapsed=perf_counter()-t
                verification=verify_session(target)
                if verification["status"]!="CONSISTENT" or r["processed_frames"]!=frames or r["source_sha256_at_end"]!=source_hash or r["source_integrity"]!="ENDPOINT_HASH_MATCH":
                    raise RuntimeError("archive replay consistency failed")
                semantics=semantic_records(target)
                if baseline is None:baseline=semantics
                if semantics!=baseline:raise RuntimeError("archive policy changed detection or event evidence")
                if pattern=="quiet" and verification["events"]!=0:raise RuntimeError("unexpected quiet event")
                if pattern!="quiet" and verification["events"]==0:raise RuntimeError("missing fixture event")
                reports[mode].append(dict(fps=frames/elapsed,elapsed_s=elapsed,archive=r["archive"],
                    verified_pngs=verification["checked_pngs"],events=verification["events"],
                    session_bytes=sum(p.stat().st_size for p in target.rglob("*") if p.is_file())))
                # Only our own temporary output, never user archives.
                import shutil
                shutil.rmtree(target)
        summary={mode:dict(fps_median=median(r["fps"] for r in rows),
                           encoded_frames_median=median(r["archive"]["encoded_frames"] for r in rows),
                           png_bytes=rows[0]["archive"]["png_bytes"],events=rows[0]["events"],
                           verified_pngs=rows[0]["verified_pngs"]) for mode,rows in reports.items()}
        return dict(format_version=1,source="SYNTHETIC_MJPG_SINGLE_INPUT",source_sha256=source_hash,
                    width=width,height=height,frames=frames,pattern=pattern,repeats=repeats,deferred_encode_workers=encode_workers,
                    equal_analysis_records=len(baseline[0]),equal_event_manifests=len(baseline[1]),
                    equal_png_hashes=sum(len(m["frames"]) for m in baseline[1]),
                    comparison="EXACT_EXCEPT_HOST_CLOCKS_METADATA_AND_EVENT_UUID",
                    summary=summary,runs=reports,
                    speedup=summary["deferred"]["fps_median"]/summary["eager"]["fps_median"],
                    real_camera_30fps="NOT_RUN",scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width",type=int,default=640);p.add_argument("--height",type=int,default=480)
    p.add_argument("--frames",type=int,default=120);p.add_argument("--repeats",type=int,default=2)
    p.add_argument("--pattern",choices=("sparse","dense","quiet"),default="sparse")
    p.add_argument("--output",type=Path)
    p.add_argument("--encode-workers",type=int,default=1)
    a=p.parse_args()
    r=compare_archive(width=a.width,height=a.height,frames=a.frames,pattern=a.pattern,repeats=a.repeats,encode_workers=a.encode_workers)
    if a.output:write_json(a.output,r)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=="__main__":main()
