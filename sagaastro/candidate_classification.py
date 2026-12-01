"""Conservative, untrained track morphology rules; never object identification.

Thresholds are provisional diagnostic gates, not empirical class boundaries.
No candidate changes capture, detection, archiving or existing track labels.
"""
from math import isfinite,hypot
from statistics import median
from .track_features import summarize_features
from .video_pts import exact_time

RULESET="PIXEL_PTS_MORPHOLOGY_V1"
RULES=dict(min_observations=4,min_path_px=12.,straightness=.95,
    elongated_px=12.,elongated_linearity=.9,compact_px=6.,
    brief_span_s=1.,persistent_span_s=3.,min_blink_peaks=3,
    blink_peak_ratio=2.,blink_interval_ratio=1.5,steady_peak_ratio=1.5,
    curved_straightness=.7,variable_peak_ratio=2.)
CLASSES=("METEOR_CANDIDATE","AIRCRAFT_CANDIDATE","SATELLITE_CANDIDATE","INSECT_CANDIDATE","UNKNOWN")

def classify_track(observations,closure,*,pts_authorized=False,context_unresolved=False):
    if not 1<=len(observations)<=10000:raise ValueError("track observation budget")
    frames=[];centers=[];features=[];times=[]
    for o in observations:
        b=o["blob"];frames.append(o["index"]);centers.append((b["x"],b["y"]))
        if type(b["pixels"]) is not int or b["pixels"]<1 or not 0<b["peak_difference"]<=255:raise ValueError("invalid component")
        features.append(b)
        times.append(exact_time(o.get("presentation_timestamp")) if pts_authorized else None)
    d=summarize_features(frames,centers,features)
    peaks=[b["peak_difference"] for b in features]
    peak_ratio=max(peaks)/min(peaks)
    timed=len(times)>=2 and all(t is not None for t in times) and all(b>a for a,b in zip(times,times[1:]))
    span=float(times[-1]-times[0]) if timed else None
    pulse_indices=[]
    # Strict local peaks with both neighboring samples below half peak.
    # This is only a sampled intensity pattern, not a validated flash period.
    for i in range(1,len(peaks)-1):
        if peaks[i]>=RULES["blink_peak_ratio"]*max(peaks[i-1],peaks[i+1]):pulse_indices.append(i)
    intervals=[float(times[b]-times[a]) for a,b in zip(pulse_indices,pulse_indices[1:])] if timed else []
    regular=len(intervals)>=2 and min(intervals)>0 and max(intervals)/min(intervals)<=RULES["blink_interval_ratio"]
    evidence=dict(**d,peak_ratio=peak_ratio,pulse_count=len(pulse_indices),pulse_intervals_s=intervals,
        regular_sampled_pulses=regular,pts_span_s=span,pts_basis="DECODED_PRESENTATION_NOT_EXPOSURE" if timed else "UNAVAILABLE",
        duration="NOT_ESTABLISHED",physical_speed=None,absolute_magnitude=None)
    reasons=[]
    if len(frames)<RULES["min_observations"]:reasons.append("INSUFFICIENT_OBSERVATIONS")
    if d["missing_between"]:reasons.append("FRAME_GAPS")
    if closure!="GAP_EXCEEDED":reasons.append("CENSORED_OR_UNRESOLVED_CLOSURE")
    if context_unresolved:reasons.append("UNRESOLVED_TRACK_CONTEXT")
    if not timed:reasons.append("NO_STRICT_PRESENTATION_TIME")
    if d["path_px"]<RULES["min_path_px"]:reasons.append("INSUFFICIENT_MOTION")
    matches=[]
    if not reasons:
        straight=d["path_straightness"];length=d["median_component_length_px"];lin=d["median_linearity"]
        if span<=RULES["brief_span_s"] and straight>=RULES["straightness"] and length>=RULES["elongated_px"] and lin is not None and lin>=RULES["elongated_linearity"]:
            matches.append("METEOR_CANDIDATE")
        if span>=RULES["persistent_span_s"] and straight>=RULES["straightness"] and regular and len(pulse_indices)>=RULES["min_blink_peaks"]:
            matches.append("AIRCRAFT_CANDIDATE")
        if span>=RULES["persistent_span_s"] and straight>=RULES["straightness"] and length<=RULES["compact_px"] and peak_ratio<=RULES["steady_peak_ratio"]:
            matches.append("SATELLITE_CANDIDATE")
        if straight<=RULES["curved_straightness"] and peak_ratio>=RULES["variable_peak_ratio"]:
            matches.append("INSECT_CANDIDATE")
        if len(matches)!=1:reasons.append("NO_UNIQUE_RULE_MATCH")
    return dict(candidate=matches[0] if len(matches)==1 and not reasons else "UNKNOWN",matched_rules=matches,
        abstention_reasons=reasons,evidence=evidence,closure=closure,probability=None,
        identity="NOT_ESTABLISHED",fireball_status="NOT_ESTABLISHED",noise_status="NOT_ESTABLISHED")

def classify_session(directory):
    from pathlib import Path
    from hashlib import sha256,file_digest
    from .verify import verify_session,_json,_regular,strict_json,MAX_JSON,EVENT
    root=Path(directory)
    paths=[root/n for n in ("session.json","summary.json","analysis.jsonl")]
    def manifest_paths():
        event_root=root/"events"
        if event_root.is_symlink() or not event_root.is_dir():raise ValueError("unsafe event root")
        result=[]
        for event in sorted(event_root.iterdir()):
            if event.is_symlink() or not event.is_dir() or not EVENT.fullmatch(event.name):raise ValueError("invalid event directory")
            result.append(event/"manifest.json")
            if len(result)>1000:raise ValueError("manifest count limit")
        return result
    def hashes():
        result={}
        for p in paths+manifest_paths():
            with _regular(p).open("rb") as f:result[p.relative_to(root).as_posix()]=file_digest(f,"sha256").hexdigest()
        return result
    before=hashes()
    if verify_session(root)["status"]!="CONSISTENT":raise ValueError("session consistency failed")
    session=_json(paths[0]);summary=_json(paths[1])
    pts_authorized=(session.get("recorded_input") or {}).get("decoder")=="pyav" and session.get("source_kind")=="recorded"
    cfg=session["profile_snapshot"]["config"]
    moving=cfg["optics"]["moving_mount"] is True or cfg["camera"]["tracking"] is True
    # Overlap is indexed by saved analysis frame, not by asserted object identity.
    by_frame={};saved_rows=0
    for path in manifest_paths():
        manifest=_json(path)
        for frame in manifest["frames"]:
            saved_rows+=1
            if saved_rows>200000:raise ValueError("saved evidence index limit")
            by_frame.setdefault(frame["frame"],set()).add(manifest["event_id"])
    active={};results={};total=0;digest=sha256()
    def close(c):
        tid=c["track_id"]
        if type(tid) is not int or tid not in active or tid in results:raise ValueError("invalid track closure")
        a=active.pop(tid);obs=a["observations"]
        if c["observations"]!=len(obs) or c["start_frame"]!=obs[0]["index"] or c["last_frame"]!=obs[-1]["index"]:raise ValueError("track closure/count mismatch")
        r=classify_track(obs,c["closure"],pts_authorized=pts_authorized,context_unresolved=moving or a["unresolved"])
        evidence_events=sorted({event for o in obs for event in by_frame.get(o["index"],())})
        saved=sum(o["index"] in by_frame for o in obs)
        results[tid]=dict(track_id=tid,start_frame=c["start_frame"],last_frame=c["last_frame"],
            overlapping_event_ids=evidence_events,observations_with_saved_png=saved,
            archive_coverage="ALL_OBSERVATIONS" if saved==len(obs) else "PARTIAL_OBSERVATIONS" if saved else "NO_SAVED_OBSERVATIONS",**r)
    with _regular(paths[2]).open("rb") as f:
        while True:
            raw=f.readline(MAX_JSON+1)
            if not raw:break
            if len(raw)>MAX_JSON:raise ValueError("analysis row exceeds limit")
            digest.update(raw);row=strict_json(raw)
            if row["type"]=="final_tracks":
                for c in row["tracks"]:close(c)
                continue
            tracking=row["tracking"]
            # Global-change or discontinuity during a pending gap is not
            # evidence that the feature disappeared normally.
            if row["discontinuity"] or row["detection"]["status"] in ("WARMUP","GLOBAL_CHANGE_UNRESOLVED") or tracking["ambiguous"]:
                for a in active.values():a["unresolved"]=True
            # Closure happens before new/link assignments in the tracker.
            for c in tracking["finished"]:close(c)
            seen=set()
            for assignment in tracking["assignments"]:
                tid=assignment["track_id"]
                if tid is None:continue
                i=assignment["component"]
                blobs=row["detection"]["blobs"]
                if type(tid) is not int or tid<1 or tid in seen or tid in results or type(i) is not int or not 0<=i<len(blobs):
                    raise ValueError("invalid track assignment")
                seen.add(tid)
                if tid not in active:
                    if len(active)+len(results)>=2000:raise ValueError("track limit exceeded")
                    active[tid]=dict(observations=[],context=(row["generation"],row["image_shape"]),unresolved=assignment["status"]!="NEW")
                a=active[tid];b=blobs[i];h,w=row["image_shape"][:2]
                if a["observations"] and assignment["status"]!="LINKED_HEURISTIC":raise ValueError("invalid continuing assignment")
                if not 0<=b["x"]<w or not 0<=b["y"]<h:raise ValueError("component outside raster")
                if a["context"]!=(row["generation"],row["image_shape"]) or assignment["status"]=="NEW_AFTER_AMBIGUITY" or row["discontinuity"]:a["unresolved"]=True
                total+=1
                if total>100000 or len(a["observations"])>=10000:raise ValueError("observation limit exceeded")
                a["observations"].append(dict(index=row["index"],blob=b,presentation_timestamp=row.get("presentation_timestamp")))
    if active or digest.hexdigest()!=before["analysis.jsonl"] or hashes()!=before:raise ValueError("unclosed tracks or session changed")
    rows=[results[i] for i in sorted(results)]
    counts={k:sum(r["candidate"]==k for r in rows) for k in CLASSES}
    return dict(format_version=1,ruleset=RULESET,thresholds=dict(RULES),input_sha256=before,
        scope="EXISTING_TRACKS_ONLY_NOT_EVENT_DETECTION",tracks=rows,counts=counts,
        track_count=len(rows),observation_count=total,source_bytes_rechecked=False,
        archive_consistency="CONSISTENT",independent_evaluation="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")

def write_classification(session,output):
    from pathlib import Path
    from .events import write_json
    if Path(output).resolve().is_relative_to(Path(session).resolve()):raise ValueError("write classification outside session")
    r=classify_session(session);write_json(output,r);return r

def main():
    import argparse,json
    from pathlib import Path
    from .events import write_json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("session",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    try:
        if a.verify:
            r=classify_session(a.session)
            from .verify import _json
            ok=_json(a.output)==r
            print("CONSISTENT" if ok else "INCONSISTENT");return 0 if ok else 2
        r=write_classification(a.session,a.output);print(json.dumps(r["counts"]));return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:p.exit(1,f"Classification failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
