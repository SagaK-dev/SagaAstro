"""Read-only session track diagnostic with explicit, unverified fixed model."""
import argparse,json
from pathlib import Path
from hashlib import sha256
from math import isfinite
from .verify import verify_session,_json,_regular,MAX_JSON
from .plate import digest_json
from .distortion import DistortedCamera
from .optics import Orientation
from .meteor_geometry import fit_great_circle,radiant_geometry
from .events import write_json

def analyze_track(directory,track_id,model):
    if type(track_id) is not int or track_id<1: raise ValueError("invalid track ID")
    root=Path(directory)
    integrity=verify_session(root)
    if integrity["status"]!="CONSISTENT": raise ValueError("session integrity check failed")
    session=_json(root/"session.json")
    snapshot=session["profile_snapshot"]
    keys={"camera","orientation","profile_id","profile_revision","config_sha256","generation",
          "image_shape","camera_motion","apparent_radiants"}
    if not isinstance(model,dict) or set(model)!=keys: raise ValueError("invalid track model envelope")
    if model["camera_motion"]!="FIXED_ASSUMED":
        raise ValueError("explicit fixed camera assumption required")
    cfg=snapshot["config"]
    if cfg["optics"]["moving_mount"] is True or cfg["camera"]["tracking"] is True:
        raise ValueError("profile declares a moving or tracking camera")
    if (model["profile_id"],model["profile_revision"],model["config_sha256"])!=(snapshot["profile_id"],snapshot["revision"],digest_json(cfg)):
        raise ValueError("model/profile context mismatch")
    gen=model["generation"];shape=model["image_shape"]
    if type(gen) is not int or gen<0 or not isinstance(shape,list) or len(shape) not in (2,3) or any(type(v) is not int or v<1 for v in shape):
        raise ValueError("invalid generation or image shape")
    camera=DistortedCamera(**model["camera"]);orientation=Orientation(**model["orientation"])
    directions=[];frames=[];media=[];features=[];closures=[];centroids=[];source_indices=[]
    digest=sha256()
    with _regular(root/"analysis.jsonl").open("rb") as handle:
        while True:
            line=handle.readline(MAX_JSON+1)
            if not line: break
            if len(line)>MAX_JSON: raise ValueError("analysis row too large")
            digest.update(line)
            row=json.loads(line)
            if row["type"]=="final_tracks":
                closures.extend(t for t in row["tracks"] if t["track_id"]==track_id)
                continue
            tracking=row["tracking"]
            closures.extend(t for t in tracking["finished"] if t["track_id"]==track_id)
            hits=[a for a in tracking["assignments"] if a["track_id"]==track_id]
            if not hits: continue
            if len(hits)!=1 or row.get("generation")!=gen or row.get("image_shape")!=shape:
                raise ValueError("track context/assignment mismatch or old session lacks shape")
            idx=hits[0]["component"];blobs=row["detection"]["blobs"]
            if type(idx) is not int or not 0<=idx<len(blobs):
                raise ValueError("invalid component index")
            b=blobs[idx]
            if not 0<=b["x"]<shape[1] or not 0<=b["y"]<shape[0]:
                raise ValueError("centroid outside sensor")
            ray=camera.pixel_to_ray(b["x"],b["y"])
            if ray is None: raise ValueError("track outside projection model")
            directions.append(orientation.camera_to_enu(ray))
            frames.append(row["index"])
            source_indices.append(row.get("source_frame_index"))
            centroids.append((b["x"],b["y"]))
            media.append(row.get("media_position_ms"))
            features.append(dict(frame=row["index"],length_px=b["length_px"],linearity=b["linearity"],
                                 peak_difference=b["peak_difference"],axis_endpoints_xy=b.get("axis_endpoints_xy")))
            if len(frames)>10000: raise ValueError("track size limit")
    if len(closures)!=1 or closures[0]["observations"]!=len(frames):
        raise ValueError("track closure/count mismatch")
    geometry=None
    reason=None
    if len(frames)<3: reason="INSUFFICIENT_DIRECTIONS"
    elif any(b!=a+1 for a,b in zip(frames,frames[1:])): reason="TRACK_HAS_FRAME_GAPS"
    elif closures[0]["closure"] in {"AMBIGUOUS_ASSOCIATION","COMPONENT_LIMIT","FRAME_DISCONTINUITY"}:
        reason="TRACK_CLOSURE_UNRESOLVED"
    else:
        try: geometry=fit_great_circle(directions)
        except ValueError as e: reason=str(e)
    # Media positions are backend-reported, not exposure timestamps. Keep
    # an explicitly diagnostic rate separate from physical speed.
    timing=dict(exposure_utc=None,exposure_uncertainty_s=None,angular_speed_deg_s=None,
                media_interval_s=None,media_interval_status="NOT_ESTABLISHED")
    if len(media)>=2 and all(type(v) in (int,float) and isfinite(v) and v>=0 for v in media) and all(b>a for a,b in zip(media,media[1:])):
        timing.update(media_interval_s=(media[-1]-media[0])/1000,
                      media_interval_status="BACKEND_REPORTED_UNVERIFIED")
    matches=[]
    radiants=model["apparent_radiants"]
    if not isinstance(radiants,list) or len(radiants)>1000:
        raise ValueError("invalid apparent radiant list")
    seen=set()
    for r in radiants:
        if not isinstance(r,dict) or set(r)!={"id","azimuth_deg","altitude_deg","frame"} or r["frame"]!="COMMON_LOCAL_ENU_DIAGNOSTIC" or not isinstance(r["id"],str) or not r["id"].strip() or r["id"] in seen:
            raise ValueError("invalid or incompatible apparent radiant")
        seen.add(r["id"])
        from .optics import horizontal_to_enu
        horizontal_to_enu(r["azimuth_deg"],r["altitude_deg"])
        if geometry is not None:
            matches.append(dict(id=r["id"],**radiant_geometry(geometry,r["azimuth_deg"],r["altitude_deg"])))
    candidates=[m["id"] for m in matches if m["status"]=="GEOMETRIC_CANDIDATE"]
    from .track_features import summarize_features
    descriptive=summarize_features(frames,centroids,features)
    return dict(format_version=1,track_id=track_id,frames=frames,source_frame_indices=source_indices,
                media_positions_ms=media,media_positions_status="BACKEND_REPORTED_UNVERIFIED",closure=closures[0]["closure"],
                descriptive_features=descriptive,endpoint_order="UNORDERED_PCA_AXIS_NOT_TEMPORAL",
                features=features,geometry=geometry,unresolved_reason=reason,timing=timing,
                apparent_radiant_comparisons=matches,geometric_candidate_ids=candidates,
                radiant_association_status=("MULTIPLE_GEOMETRIC_CANDIDATES" if len(candidates)>1 else
                                            "ONE_GEOMETRIC_CANDIDATE" if candidates else "NO_GEOMETRIC_CANDIDATE"),
                classification="NOT_ESTABLISHED",shower_membership="NOT_ESTABLISHED",
                model_status="CALLER_SUPPLIED_FIXED_ASSUMPTION_NOT_CALIBRATED",
                model_sha256=digest_json(model),analysis_sha256=digest.hexdigest(),
                session_metadata_sha256=digest_json(session),archive_consistency=integrity["status"],
                scientific_validity="NOT_ESTABLISHED")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("session",type=Path)
    p.add_argument("track_id",type=int)
    p.add_argument("model",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    try:
        with a.model.open("rb") as f: data=f.read(1024*1024+1)
        if len(data)>1024*1024: raise ValueError("model exceeds 1 MiB")
        report=analyze_track(a.session,a.track_id,json.loads(data))
        write_json(a.output,report)
        print(report["radiant_association_status"])
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:
        p.exit(1,f"Track diagnostic failed: {e}\n")

if __name__=="__main__": main()
