"""Read-only consistency check, not authentication or scientific validation."""
import argparse
import hashlib
import json
from pathlib import Path
import re

MAX_JSON=32*1024*1024
EVENT=re.compile(r"event-[0-9a-f]{32}")
FRAME=re.compile(r"frame-[0-9]{12,}\.png")

def _regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or non-regular file: {path.name}")
    return path

def _json(path):
    with _regular(path).open("rb") as f:
        data=f.read(MAX_JSON+1)
    if len(data)>MAX_JSON: raise ValueError("JSON exceeds verifier limit")
    value=json.loads(data)
    if not isinstance(value,dict): raise ValueError("expected JSON object")
    return value

def verify_session(directory):
    root=Path(directory)
    errors=[]
    checked=events=total_bytes=processed=0
    try:
        session=_json(root/"session.json")
        summary=_json(root/"summary.json")
        if session.get("format_version")!=1: raise ValueError("unsupported session format")
        last=-1
        final=False
        with _regular(root/"analysis.jsonl").open("rb") as f:
            while True:
                line=f.readline(MAX_JSON+1)
                if not line: break
                if len(line)>MAX_JSON: raise ValueError("analysis row too large")
                row=json.loads(line)
                if final: raise ValueError("rows after final_tracks")
                if row["type"]=="frame":
                    index=row["index"]
                    if type(index) is not int or index<=last:
                        raise ValueError("non-increasing analysis frame")
                    last=index
                    processed+=1
                elif row["type"]=="final_tracks":
                    final=True
                else:
                    raise ValueError("unknown analysis record")
        if not final or processed!=summary["processed_frames"]:
            errors.append("analysis incomplete or frame count mismatch")
        event_root=root/"events"
        if event_root.is_symlink() or not event_root.is_dir():
            raise ValueError("missing or unsafe event directory")
        for event in sorted(event_root.iterdir()):
            if not EVENT.fullmatch(event.name) or not event.is_dir() or event.is_symlink():
                errors.append("unexpected event entry")
                continue
            events+=1
            try:
                m=_json(event/"manifest.json")
                if m.get("event_id")!=event.name or m.get("format_version")!=1:
                    raise ValueError("event identity/format mismatch")
                indices=[]
                expected={"manifest.json"}
                for row in m["frames"]:
                    index,name=row["frame"],row["file"]
                    if type(index) is not int or index<0 or not isinstance(name,str) or not FRAME.fullmatch(name) or name!=f"frame-{index:012d}.png":
                        raise ValueError("unsafe or invalid frame name")
                    if indices and index<=indices[-1]: raise ValueError("non-increasing manifest frame")
                    indices.append(index)
                    expected.add(name)
                    path=_regular(event/name)
                    with path.open("rb") as f:
                        digest=hashlib.file_digest(f,"sha256").hexdigest()
                    size=path.stat().st_size
                    total_bytes+=size
                    checked+=1
                    if digest!=row["sha256"] or size!=row["bytes"]:
                        errors.append(f"{event.name}/{name}: hash or size mismatch")
                if {p.name for p in event.iterdir()}!=expected:
                    errors.append(f"{event.name}: extra or missing files")
                if m.get("trigger_saved")!=(m["trigger_frame"] in indices):
                    errors.append(f"{event.name}: trigger presence mismatch")
                if m.get("pre_frames_saved")!=sum(i<m["trigger_frame"] for i in indices):
                    errors.append(f"{event.name}: pre-roll count mismatch")
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as error:
                errors.append(f"{event.name}: {error}")
        if events!=summary["archive"]["events"] or total_bytes!=summary["archive"]["png_bytes"]:
            errors.append("archive summary count/byte mismatch")
        if summary.get("source_integrity") in {"ENDPOINT_HASH_MISMATCH","FINAL_HASH_UNAVAILABLE"}:
            errors.append("recorded source endpoint verification failed")
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as error:
        errors.append(str(error))
    return dict(status="CONSISTENT" if not errors else "INCONSISTENT",
                processed_frames=processed,events=events,checked_pngs=checked,
                png_bytes=total_bytes,errors=errors,authentication="NOT_ESTABLISHED",
                scientific_validity="NOT_ESTABLISHED")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("session",type=Path)
    args=p.parse_args()
    result=verify_session(args.session)
    print(json.dumps(result,indent=2))
    return 0 if result["status"]=="CONSISTENT" else 1

if __name__=="__main__": raise SystemExit(main())
