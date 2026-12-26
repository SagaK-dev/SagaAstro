"""Read-only consistency check, not authentication or scientific validation."""
import argparse
import hashlib
import json
from math import isfinite
from pathlib import Path
import re

MAX_JSON=32*1024*1024
EVENT=re.compile(r"event-[0-9a-f]{32}")
FRAME=re.compile(r"frame-[0-9]{12,}\.png")

def _regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or non-regular file: {path.name}")
    return path

def strict_json(data):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError("duplicate JSON key")
            result[key]=value
        return result
    def invalid_constant(value):raise ValueError("nonfinite JSON constant")
    def finite_float(value):
        result=float(value)
        if not isfinite(result):raise ValueError("nonfinite JSON number")
        return result
    return json.loads(data,object_pairs_hook=unique,parse_constant=invalid_constant,parse_float=finite_float)

def _json(path):
    with _regular(path).open("rb") as f:
        data=f.read(MAX_JSON+1)
    if len(data)>MAX_JSON: raise ValueError("JSON exceeds verifier limit")
    value=strict_json(data)
    if not isinstance(value,dict): raise ValueError("expected JSON object")
    return value

def verify_session(directory):
    root=Path(directory)
    errors=[]
    checked=events=total_bytes=processed=0
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe session root")
        session=_json(root/"session.json")
        summary=_json(root/"summary.json")
        if session.get("format_version")!=1: raise ValueError("unsupported session format")
        recorded=session.get('recorded_input')
        if recorded is not None:
            from .video_input import frame_range
            start,end=frame_range(recorded['start_frame'],recorded['end_frame_exclusive'])
        from .video_pts import PresentationMonitor,milliseconds
        decoder=recorded.get('decoder','opencv') if recorded else 'opencv'
        if decoder not in ('opencv','pyav'):raise ValueError('invalid recorded decoder')
        pts=PresentationMonitor() if decoder=='pyav' else None
        last=-1
        final=False
        with _regular(root/"analysis.jsonl").open("rb") as f:
            while True:
                line=f.readline(MAX_JSON+1)
                if not line: break
                if len(line)>MAX_JSON: raise ValueError("analysis row too large")
                row=strict_json(line)
                if final: raise ValueError("rows after final_tracks")
                if row["type"]=="frame":
                    index=row["index"]
                    if type(index) is not int or index<=last:
                        raise ValueError("non-increasing analysis frame")
                    if recorded is not None and (index!=processed or row.get('source_frame_index')!=start+processed or (end is not None and start+processed>=end)):
                        raise ValueError('recorded source frame range mismatch')
                    if pts is not None:
                        stamp=row['presentation_timestamp']
                        pts.sample(stamp)
                        if row['media_position_ms']!=milliseconds(stamp) or row['timing_status']!=('DECODED_PTS_NOT_EXPOSURE' if stamp is not None else 'PTS_MISSING') or row['exposure_utc'] is not None:
                            raise ValueError('presentation timestamp row mismatch')
                    elif row.get('presentation_timestamp') is not None:raise ValueError('unexpected PTS for default decoder')
                    last=index
                    processed+=1
                elif row["type"]=="final_tracks":
                    final=True
                else:
                    raise ValueError("unknown analysis record")
        if not final or processed!=summary["processed_frames"]:
            errors.append("analysis incomplete or frame count mismatch")
        if recorded is not None:
            rr=summary['recorded_range']
            if pts is not None and (rr.get('presentation_timing')!=pts.report() or rr.get('timestamp_basis')!='DECODED_PRESENTATION_TIMESTAMP'):
                errors.append('PTS summary mismatch')
            if rr['start_frame']!=start or rr['end_frame_exclusive']!=end or rr['decoded_range_count']!=processed or rr['first_source_frame']!=(start if processed else None) or rr['last_source_frame']!=(start+processed-1 if processed else None):
                errors.append('recorded range summary mismatch')
            limit=recorded["max_frames"]
            if limit is not None and (type(limit) is not int or limit<1):raise ValueError("invalid recorded max_frames")
            requested=end-start if end is not None else None
            if limit is not None:requested=min(requested,limit) if requested is not None else limit
            skipped=summary["capture"]["source_frames_skipped"]
            if type(skipped) is not int or not 0<=skipped<=start or (processed and skipped!=start) or rr["skipped_frames"]!=skipped or rr["requested_count"]!=requested:
                errors.append("recorded range accounting mismatch")
            expected=("REQUESTED_COUNT_PROCESSED" if requested is not None and processed==requested else
                      "USER_STOPPED" if summary["termination"]=="USER_STOP" else
                      "REQUESTED_COUNT_NOT_REACHED" if requested is not None or skipped<start or processed==0 else
                      "EOF_OR_DECODE_FAILURE_UNRESOLVED")
            if rr["status"]!=expected or (requested is not None and processed>requested):
                errors.append("recorded range completion mismatch")
        evidence_indices=set();evidence_pts={}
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
                    if recorded is not None and row['metadata'].get('source_frame_index')!=start+index:
                        raise ValueError('recorded evidence source index mismatch')
                    indices.append(index)
                    evidence_indices.add(index)
                    if pts is not None:
                        from .video_pts import exact_time
                        meta=row['metadata'];stamp=meta['presentation_timestamp']
                        exact_time(stamp)
                        if meta['media_position_ms']!=milliseconds(stamp) or meta['timing_status']!=('DECODED_PTS_NOT_EXPOSURE' if stamp is not None else 'PTS_MISSING'):
                            raise ValueError('evidence PTS metadata mismatch')
                        if index in evidence_pts and evidence_pts[index]!=stamp:raise ValueError('conflicting evidence PTS')
                        evidence_pts[index]=stamp
                    if len(evidence_indices)>1000000:raise ValueError("evidence index verification limit exceeded")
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
                if type(m["trigger_frame"]) is not int or m["trigger_frame"]<0:
                    raise ValueError("invalid trigger index")
                if m.get("trigger_saved")!=(m["trigger_frame"] in indices):
                    errors.append(f"{event.name}: trigger presence mismatch")
                if m.get("pre_frames_saved")!=sum(i<m["trigger_frame"] for i in indices):
                    errors.append(f"{event.name}: pre-roll count mismatch")
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as error:
                errors.append(f"{event.name}: {error}")
        # Bounded set of evidence indices; stream the analysis log again rather
        # than retaining every frame of a potentially long observation.
        if evidence_indices:
            with _regular(root/"analysis.jsonl").open("rb") as f:
                while evidence_indices:
                    line=f.readline(MAX_JSON+1)
                    if not line:break
                    if len(line)>MAX_JSON:raise ValueError("analysis row too large")
                    row=strict_json(line)
                    if row["type"]=="frame":
                        if row["index"] in evidence_pts and row.get("presentation_timestamp")!=evidence_pts[row["index"]]:
                            errors.append("evidence PTS differs from analysis")
                        evidence_indices.discard(row["index"])
            if evidence_indices:errors.append("evidence frame absent from analysis log")
        for key in ("capture","archive"):
            section=summary.get(key,{})
            if "queue_metrics" in section:
                q=section["queue_metrics"]
                counts=[q[k] for k in ("capacity","high_water","put_count","get_count","remaining")]
                buckets=q["residence_bucket_counts"]
                if any(type(v) is not int or v<0 for v in counts) or not 0<=q["remaining"]<=q["high_water"]<=q["capacity"] or q["put_count"]-q["get_count"]!=q["remaining"] or not isinstance(buckets,list) or len(buckets)!=10 or any(type(v) is not int or v<0 for v in buckets) or sum(buckets)!=q["get_count"]:
                    errors.append(f"{key}: queue metrics inconsistent")
                if key=="capture" and (q["put_count"]!=section["enqueued"] or q["get_count"]!=processed or q["remaining"]!=section["unconsumed"] or section["read_count"]!=section["enqueued"]+section["queue_drops"]+section["stop_discards"]):
                    errors.append("capture: frame accounting mismatch")
                if key=="archive" and (q["put_count"]!=processed+1 or q["get_count"]!=processed+1 or q["remaining"]!=0 or section["submitted_frames"]!=processed or section["written_frames"]!=processed):
                    errors.append("archive: frame/sentinel accounting mismatch")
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
