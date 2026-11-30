"""Verified recorded-session event index; media timestamps remain unverified."""
from pathlib import Path
from math import isfinite
from hashlib import file_digest
import csv
from .verify import verify_session,_json,_regular,strict_json,MAX_JSON
from .events import write_json

def media_ms(value):
    return value if type(value) in (int,float) and isfinite(value) and value>=0 else None

def event_index(directory):
    root=Path(directory)
    check=verify_session(root)
    if check["status"]!="CONSISTENT":raise ValueError("session integrity check failed")
    session=_json(root/"session.json");summary=_json(root/"summary.json")
    if session["source_kind"]!="recorded":raise ValueError("recorded session required")
    if summary.get("source_integrity")!="ENDPOINT_HASH_MATCH":raise ValueError("source endpoint hash not established")
    manifests={}
    for p in sorted((root/"events").iterdir()):
        m=_json(p/"manifest.json")
        key=m["trigger_frame"]
        if key in manifests:raise ValueError("duplicate event trigger")
        manifests[key]=m
        if len(manifests)>10000:raise ValueError("event index limit")
    rows=[];digest=None
    with _regular(root/"analysis.jsonl").open("rb") as f:
        from hashlib import sha256
        h=sha256()
        while True:
            line=f.readline(MAX_JSON+1)
            if not line:break
            if len(line)>MAX_JSON:raise ValueError("analysis row too large")
            h.update(line)
            row=strict_json(line)
            if row["type"]!="frame" or row["index"] not in manifests:continue
            m=manifests.pop(row["index"])
            saved=m["frames"]
            ids=sorted({a["track_id"] for a in row["tracking"]["assignments"]})
            if any(type(i) is not int or i<1 for i in ids):raise ValueError("invalid track ID")
            rows.append(dict(event_id=m["event_id"],trigger_analysis_frame=row["index"],
                trigger_source_frame=row.get("source_frame_index"),
                trigger_media_position_ms=media_ms(row.get("media_position_ms")),
                media_time_status="DECODED_PTS_NOT_EXPOSURE" if row.get("presentation_timestamp") is not None else "BACKEND_REPORTED_UNVERIFIED" if media_ms(row.get("media_position_ms")) is not None else "UNKNOWN",
                trigger_presentation_timestamp=row.get("presentation_timestamp"),
                first_saved_source_frame=saved[0]["metadata"].get("source_frame_index") if saved else None,
                last_saved_source_frame=saved[-1]["metadata"].get("source_frame_index") if saved else None,
                saved_frames=len(saved),trigger_saved=m["trigger_saved"],
                pre_frames_saved=m["pre_frames_saved"],track_ids_at_trigger=ids,
                component_count_at_trigger=len(row["detection"]["blobs"]),
                archive_termination=m["termination"],classification="NOT_ESTABLISHED"))
        digest=h.hexdigest()
    if manifests:raise ValueError("event trigger absent from analysis")
    return dict(format_version=1,source_sha256=session["source_sha256_at_start"],
                source_name=(session.get("recorded_input") or {}).get("name"),
                source_properties=summary["capture"].get("source_properties"),
                recorded_range=summary.get("recorded_range"),termination=summary["termination"],
                processed_frames=summary["processed_frames"],suppressed_triggers=summary["archive"]["suppressed_triggers"],
                archive_consistency=check["status"],analysis_sha256=digest,
                events=rows,capture_utc=None,scientific_validity="NOT_ESTABLISHED")

FIELDS=("event_id","trigger_analysis_frame","trigger_source_frame","trigger_media_position_ms",
        "media_time_status","trigger_presentation_timestamp","first_saved_source_frame","last_saved_source_frame","saved_frames",
        "trigger_saved","pre_frames_saved","track_ids_at_trigger","component_count_at_trigger",
        "archive_termination","classification")

def export_index(directory,output,*,format="csv"):
    if format not in ("csv","json"):raise ValueError("invalid report format")
    root=Path(directory).resolve(strict=True);target=Path(output).resolve()
    if root==target or root in target.parents:raise ValueError("report must be outside original session")
    if target.exists():raise FileExistsError("report already exists")
    r=event_index(root)
    if format=="json":write_json(target,r)
    else:
        def safe(v):
            if isinstance(v,dict):
                import json
                return json.dumps(v,sort_keys=True,separators=(",",":"))
            if isinstance(v,list):return ";".join(map(str,v))
            # Manifest text is untrusted even after a consistency check.
            if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@","\t","\r")):return "'"+v
            return v
        with target.open("x",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=FIELDS)
            writer.writeheader()
            for row in r["events"]:writer.writerow({k:safe(row[k]) for k in FIELDS})
    return r

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("session",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--format",choices=("csv","json"),default="csv")
    a=p.parse_args()
    try:
        r=export_index(a.session,a.output,format=a.format)
        print(json.dumps(dict(events=len(r["events"]),suppressed_triggers=r["suppressed_triggers"],
                              scientific_validity=r["scientific_validity"]),allow_nan=False))
    except (OSError,ValueError,TypeError,KeyError) as e:p.exit(1,f"Report failed: {e}\n")

if __name__=="__main__":main()
