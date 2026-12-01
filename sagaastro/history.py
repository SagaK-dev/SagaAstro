"""Read-only, nonrecursive local session discovery and explicit inspection."""
from pathlib import Path
from .verify import _json,verify_session
from .events import write_json
from hashlib import file_digest
import json

def _folder(path):
    path=Path(path)
    if path.is_symlink() or not path.is_dir(): raise ValueError("expected local non-symlink directory")
    return path

def scan_sessions(parent,*,limit=1000):
    if type(limit) is not int or not 1<=limit<=10000: raise ValueError("invalid scan limit")
    parent=_folder(parent)
    rows=[];scanned=0;truncated=False
    # Bounded directory enumeration. Do not recurse or follow symlinks.
    for path in parent.iterdir():
        if scanned>=limit:
            truncated=True;break
        scanned+=1
        if path.is_symlink() or not path.is_dir() or not (path/"session.json").exists():continue
        try:
            s=_json(path/"session.json")
            if s.get("format_version")!=1:raise ValueError("unsupported session")
            row=dict(name=path.name,created_utc=s.get("created_utc"),source_kind=s.get("source_kind"),
                     profile_id=s.get("profile_snapshot",{}).get("profile_id"),
                     profile_revision=s.get("profile_snapshot",{}).get("revision"),
                     completion="INCOMPLETE",processed_frames=None,events=None,integrity="NOT_RUN")
            if (path/"summary.json").exists():
                summary=_json(path/"summary.json")
                row.update(completion="SUMMARY_PRESENT_UNVERIFIED",processed_frames=summary["processed_frames"],
                           events=summary["archive"]["events"])
            rows.append(row)
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            rows.append(dict(name=path.name,completion="UNREADABLE",integrity="NOT_RUN"))
    return dict(sessions=sorted(rows,key=lambda r:(str(r.get("created_utc") or ""),r["name"]),reverse=True),
                scanned_entries=scanned,truncated=truncated)

def inspect_session(directory):
    root=_folder(directory)
    result=verify_session(root)
    if result["status"]!="CONSISTENT":return dict(integrity=result,events=[])
    events=[]
    for p in sorted((root/"events").iterdir()):
        m=_json(p/"manifest.json")
        trigger=next((r for r in m["frames"] if r["frame"]==m["trigger_frame"]),None)
        metadata=trigger["metadata"] if trigger is not None else {}
        events.append(dict(event_id=p.name,trigger_frame=m["trigger_frame"],
                           trigger_source_frame=metadata.get("source_frame_index"),
                           trigger_media_position_ms=metadata.get("media_position_ms"),
                           frames=len(m["frames"]),termination=m["termination"],
                           classification=m["classification"]))
    return dict(integrity=result,events=events)

def reanalyze(source_session,video,destination,*,min_delta=None,limit=None):
    """Replay exact recorded source into a separate sibling session.
    No inference from partial PNG archive; original session is never edited.
    """
    from .observe import observe
    from .config import validate
    from copy import deepcopy
    root=_folder(source_session).resolve()
    destination=Path(destination).resolve()
    if destination.exists() or root==destination or root in destination.parents:
        raise ValueError("reanalysis destination must be new and outside original session")
    if verify_session(root)["status"]!="CONSISTENT":raise ValueError("original session inconsistent")
    session=_json(root/"session.json");summary=_json(root/"summary.json")
    expected=session.get("source_sha256_at_start")
    if session.get("source_kind")!="recorded" or not expected or summary.get("source_integrity")!="ENDPOINT_HASH_MATCH" or summary.get("source_sha256_at_end")!=expected:
        raise ValueError("original recorded source identity not established")
    video=Path(video).resolve(strict=True)
    if not video.is_file():raise ValueError("source must be a file")
    with video.open("rb") as f: digest=file_digest(f,"sha256").hexdigest()
    if digest!=expected:raise ValueError("recorded source hash mismatch")
    snapshot=deepcopy(session["profile_snapshot"])
    if min_delta is not None:snapshot["config"]["detection"]["background_threshold"]=min_delta
    snapshot["config"]=validate(snapshot["config"])
    # The modified config is an analysis override, not the stored profile revision.
    snapshot["source"]="REANALYSIS_DERIVED_SNAPSHOT"
    snapshot["analysis_overrides"]={"detection.background_threshold":min_delta} if min_delta is not None else {}
    original_hashes={}
    for name in ("session.json","summary.json","analysis.jsonl"):
        with (root/name).open("rb") as f:original_hashes[name]=file_digest(f,"sha256").hexdigest()
    params=session["effective_parameters"]
    recorded=session.get("recorded_input") or {}
    if limit is None:limit=recorded.get("max_frames")
    result=observe(video,destination,snapshot=snapshot,limit=limit,start_frame=recorded.get("start_frame",0),end_frame=recorded.get("end_frame_exclusive"),
                   pre=params["pre_frames"],post=params["post_frames"],
                   queue_capacity=params["queue_capacity"],session_bytes=params["session_png_bytes_limit"],png_compression=params.get("png_compression"),
                   archive_policy=params.get("archive_policy","eager"),ring_bytes=params.get("ring_bytes",32*1024*1024),
                   archive_queue_capacity=params.get("archive_queue_capacity",2),encode_workers=params.get("encode_workers",1),decoder=recorded.get("decoder","opencv"))
    new=_json(destination/"session.json")
    same_input=new["source_sha256_at_start"]==expected and result["source_integrity"]=="ENDPOINT_HASH_MATCH"
    write_json(destination/"reanalysis.json",dict(format_version=1,parent_hashes=original_hashes,
        expected_source_sha256=expected,source_comparison="ENDPOINT_HASH_MATCH" if same_input else "MISMATCH_OR_UNKNOWN",
        overrides=snapshot["analysis_overrides"],requested_frame_limit=limit,recorded_range=result.get('recorded_range'),
        scientific_validity="NOT_ESTABLISHED"))
    if not same_input:raise ValueError("reanalysis source mismatch")
    return result

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    scan=sub.add_parser("scan");scan.add_argument("parent",type=Path)
    inspect=sub.add_parser("inspect");inspect.add_argument("session",type=Path)
    replay=sub.add_parser("reanalyze");replay.add_argument("session",type=Path);replay.add_argument("video",type=Path);replay.add_argument("destination",type=Path)
    replay.add_argument("--min-delta",type=float);replay.add_argument("--max-frames",type=int)
    a=p.parse_args()
    try:
        result=(scan_sessions(a.parent) if a.command=="scan" else inspect_session(a.session) if a.command=="inspect" else
                reanalyze(a.session,a.video,a.destination,min_delta=a.min_delta,limit=a.max_frames))
        print(json.dumps(result,indent=2,allow_nan=False))
        return 1 if a.command=="inspect" and result["integrity"]["status"]!="CONSISTENT" else 0
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,ImportError) as e:p.exit(1,f"History operation failed: {e}\n")

if __name__=="__main__":raise SystemExit(main())
