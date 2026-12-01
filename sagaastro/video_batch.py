"""Sequential explicit recorded-file batch; independent local sessions."""
from pathlib import Path
import json
from .video_input import video_path,frame_range
from .events import write_json
from .observe import observe,profile_snapshot
from .verify import verify_session

def run_batch(videos,destination,*,snapshot=None,start_frame=0,end_frame=None,max_frames=None,
              archive_policy="eager",pre=5,post=5,session_bytes=512*1024*1024,decoder="opencv"):
    if decoder not in ("opencv","pyav"):raise ValueError("invalid decoder")
    frame_range(start_frame,end_frame)
    if max_frames is not None and (type(max_frames) is not int or max_frames<1):
        raise ValueError("invalid frame count")
    if archive_policy not in ("eager","deferred"):raise ValueError("invalid archive policy")
    if any(type(v) is not int or not 0<=v<=300 for v in (pre,post)):raise ValueError("invalid pre/post window")
    if type(session_bytes) is not int or session_bytes<1:raise ValueError("invalid per-session storage limit")
    inputs=[Path(p).expanduser() for p in videos]
    if not 1<=len(inputs)<=100:raise ValueError("select 1–100 explicit video files")
    resolved=[p.resolve() for p in inputs]
    if len(set(resolved))!=len(resolved):raise ValueError("duplicate input path")
    root=Path(destination)
    root.mkdir(parents=True,exist_ok=False)
    write_json(root/"batch-plan.json",dict(format_version=1,source_names=[p.name for p in inputs],
        requested_range=dict(start_frame=start_frame,end_frame_exclusive=end_frame,max_frames=max_frames),
        decoder=decoder,archive_policy=archive_policy,pre_frames=pre,post_frames=post,
        per_session_png_byte_limit=session_bytes,source="EXPLICIT_LOCAL_FILES",
        failure_policy="CONTINUE_INDEPENDENT_INPUTS",scientific_validity="NOT_ESTABLISHED"))
    rows=[]
    with (root/"batch-results.jsonl").open("x",encoding="utf-8") as log:
        for i,path in enumerate(inputs,1):
            name=f"video-{i:04d}"
            row=dict(input_number=i,source_name=path.name,session=name)
            try:
                source=video_path(path)
                summary=observe(source,root/name,snapshot=snapshot,start_frame=start_frame,end_frame=end_frame,
                    limit=max_frames,archive_policy=archive_policy,pre=pre,post=post,session_bytes=session_bytes,progress=True,decoder=decoder)
                check=verify_session(root/name)
                rr=summary["recorded_range"]
                status=("INCONSISTENT" if check["status"]!="CONSISTENT" else
                        "RANGE_PROCESSED" if rr["status"]=="REQUESTED_COUNT_PROCESSED" else
                        "EOF_OR_DECODE_FAILURE_UNRESOLVED" if rr["status"]=="EOF_OR_DECODE_FAILURE_UNRESOLVED" else
                        rr["status"])
                row.update(status=status,processed_frames=summary["processed_frames"],
                    source_sha256=summary["source_sha256_at_end"],recorded_range=rr,
                    events=summary["archive"]["events"],suppressed_triggers=summary["archive"]["suppressed_triggers"],
                    archive_consistency=check["status"])
            except (OSError,ValueError,RuntimeError,TypeError,KeyError) as error:
                row.update(status="FAILED",error=str(error))
            rows.append(row)
            log.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n");log.flush()
    good={"RANGE_PROCESSED","EOF_OR_DECODE_FAILURE_UNRESOLVED"}
    result=dict(format_version=1,inputs=len(inputs),results=rows,
                structurally_processed=sum(r["status"] in good for r in rows),
                failed_or_incomplete=sum(r["status"] not in good for r in rows),
                whole_file_completion="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")
    write_json(root/"batch-summary.json",result)
    return result

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("videos",nargs="+",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--start-frame",type=int,default=0);p.add_argument("--end-frame",type=int)
    p.add_argument("--max-frames",type=int);p.add_argument("--archive-policy",choices=("eager","deferred"),default="eager")
    p.add_argument("--db",type=Path);p.add_argument("--profile");p.add_argument("--revision",type=int)
    p.add_argument("--decoder",choices=("opencv","pyav"),default="opencv")
    a=p.parse_args()
    try:
        r=run_batch(a.videos,a.output,snapshot=profile_snapshot(a.db,a.profile,a.revision),
                   start_frame=a.start_frame,end_frame=a.end_frame,max_frames=a.max_frames,archive_policy=a.archive_policy,decoder=a.decoder)
        print(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False))
        return 2 if r["failed_or_incomplete"] else 0
    except (OSError,ValueError,RuntimeError,KeyError) as e:p.exit(1,f"Batch failed: {e}\n")

if __name__=="__main__":raise SystemExit(main())
