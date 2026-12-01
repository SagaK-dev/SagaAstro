"""Bounded photo discovery, rough date/direction and selectable overlays.

Star-pattern identification is a diagnostic, never a confirmed identity.
Time-window samples are not a continuous visibility search.
"""
from pathlib import Path
from datetime import timedelta
from math import tan,radians,hypot,isfinite,atan2,degrees,ceil
from hashlib import sha256
from dataclasses import asdict
from types import SimpleNamespace
from .astronomy import _utc
from .catalog import load_catalog,predict
from .sky_labels import load_labels
from .distortion import DistortedCamera
from .optics import horizontal_to_enu,enu_to_horizontal
from .matching import associate,PredictedPoint
from .photo_input import load_photo,SUFFIXES
from .photo_attitude import solve_photo_attitude
from .sky_index import build_index
from .ephemeris import BODIES,solar_system
from .target_search import number
from .verify import strict_json,_regular

MAX_WINDOW_SECONDS=31*86400

def camera_hypotheses(w,h,exif,*,horizontal_fov=None):
    # Fixed centered pinhole/zero distortion, discrete scale hypotheses.
    if horizontal_fov is not None:
        f=w/(2*tan(radians(number(horizontal_fov,8,140))/2))
        candidates=[(f,"CALLER_HORIZONTAL_FOV")]
    else:
        eq=exif.get("focal_length_35mm")
        if type(eq) in (int,float) and isfinite(eq) and 8<=eq<=300:
            f=hypot(w,h)*eq/hypot(36,24)
            candidates=[(f*k,"EXIF_35MM_DIAGONAL_APPROXIMATION") for k in (.95,1.,1.05)]
        else:
            candidates=[(w/(2*tan(radians(v)/2)),"DISCRETE_FOV_HYPOTHESIS") for v in (20,30,40,50,60,70,80,90,110)]
    return [(DistortedCamera(f,(w-1)/2,(h-1)/2,max_theta_deg=85),basis) for f,basis in candidates]

def _time_samples(start,end):
    duration=(end-start).total_seconds()
    if not 0<=duration<=MAX_WINDOW_SECONDS:raise ValueError("time window must be 0–31 days")
    n=1 if duration==0 else 5 if duration<=3600 else 9
    return [start+(end-start)*i/(n-1) for i in range(n)] if n>1 else [start]

def satellite_sample_times(start,end,count):
    if type(count) is not int or not 1<=count<=16:raise ValueError('invalid satellite count')
    coarse=_time_samples(start,end);duration=(end-start).total_seconds()
    if duration==0:return coarse,'EXACT_CALLER_TIME'
    if duration>120:
        from .satellite_window import grid,MAX_WINDOW_S,SCOPE
        return (grid(start,end,count),SCOPE) if duration<=MAX_WINDOW_S else (coarse,'COARSE_NOT_PASS_SEARCH')
    n=min(512//count,ceil(duration)+1)
    return [start+(end-start)*i/(n-1) for i in range(n)],'BOUNDED_SHORT_WINDOW_SAMPLES_NOT_CONTINUOUS'

def discover_photo(source,catalog,labels,*,latitude_deg,longitude_deg,height_m,start_utc,end_utc,
                   azimuth_deg=None,azimuth_tolerance_deg=45,horizontal_fov=None,satellites=(),allow_prediction=False,exposure_s=None,_allow_tight_satellite=True):
    import numpy as np
    coords=(number(latitude_deg,-90,90),number(longitude_deg,-180,180),number(height_m,-12000,100000))
    start,end=_utc(start_utc),_utc(end_utc);samples=_time_samples(start,end);middle=start+(end-start)/2
    exposure=number(exposure_s,.000001,30) if exposure_s is not None else None
    if exposure is not None and start!=end:raise ValueError('explicit exposure matching requires an exact caller midpoint')
    if azimuth_deg is not None:azimuth_deg=number(azimuth_deg,0,360)%360
    tol=number(azimuth_tolerance_deg,5,180)
    if type(allow_prediction) is not bool:raise ValueError("invalid EOP policy")
    if not 8<=len(catalog.stars)<=5000:raise ValueError("discovery requires 8–5000 local reference stars")
    sats=list(satellites)
    if len(sats)>16:raise ValueError("max 16 local satellite TLE records")
    from .satellite import load_tle
    sat_records=[]
    for row in sats:
        if not isinstance(row,dict) or set(row)!={"name","line1","line2","source"} or any(not isinstance(row[k],str) or not row[k].strip() or len(row[k])>512 for k in row):raise ValueError("invalid local satellite record")
        sat,digest=load_tle(row["line1"],row["line2"])
        sat_records.append((sat,digest,row))
    if len({s.satnum for s,_,_ in sat_records})!=len(sat_records):raise ValueError("duplicate satellite ID")
    sat_times,sat_scope=satellite_sample_times(start,end,len(sat_records)) if sat_records else ([], 'NO_LOCAL_TLES')
    path=Path(source)
    if path.suffix.lower() not in SUFFIXES:raise ValueError("discovery currently accepts ordinary raster photos only")
    # Native <=16MP or full decode of <=48MP followed by bounded resize.
    image,meta=load_photo(_regular(path),analysis_max_pixels=4_000_000)
    h,w=image.shape[:2]
    initial=predict(catalog,middle,*coords,max_stars=5000,allow_prediction=allow_prediction)
    # Include below-horizon directions in the seed because approximate time
    # may put an actually photographed star below the representative horizon.
    refs=initial["stars"]
    # Build once per image; all catalog stars still compete at the pixel gate.
    # Limit seed subset to bright stars to bound dense triangle indexing.
    # Brightness-ranked progressive seed catalog. This is a bounded heuristic,
    # not exhaustive across faint-star hypotheses. Full catalog participates
    # in every pixel association and withheld gate.
    tiers=sorted({min(len(refs),v) for v in (256,512,1500)})
    trials=[];passed=[];focal_diagnostic=None;seed_limit=tiers[-1]
    for seed_limit in tiers:
        index=build_index(refs[:seed_limit],max_stars=5000,neighbors=10,radius_deg=45,triangle_gate_deg=.10,max_triangles=200000)
        if horizontal_fov is None:
            from .focal_search import proposal_camera
            camera,focal_diagnostic=proposal_camera(image,index,include_competitors=True)
            if focal_diagnostic["status"]=="COMPETING_FOCAL_PROPOSALS":
                from .focal_search import resolve_competing_focal
                selected,focal_diagnostic,checks=resolve_competing_focal(image,index,refs,focal_diagnostic,seed_catalog_limit=seed_limit)
                trials.extend(checks)
                if selected is not None:passed.append(selected)
                break
            if focal_diagnostic["status"]=="RADIAL_FOCAL_PROPOSAL_ONLY":
                from .focal_search import resolve_radial_focal
                selected,focal_diagnostic,checks=resolve_radial_focal(image,index,refs,focal_diagnostic,seed_catalog_limit=seed_limit)
                trials.extend(checks)
                if selected is not None:passed.append(selected)
                break
            if camera is None:
                trials.append(dict(seed_catalog_count=seed_limit,status=focal_diagnostic["status"],focal_px=None,basis="CONTINUOUS_PINHOLE_FOCAL_PROPOSAL",withheld_matches=0))
                if focal_diagnostic["status"]!="NO_FOCAL_CONSENSUS":break
                continue
            hypotheses=[(camera,"CONTINUOUS_PINHOLE_FOCAL_PROPOSAL")]
        else:hypotheses=camera_hypotheses(w,h,meta.get("exif",{}),horizontal_fov=horizontal_fov)
        camera,basis=hypotheses[0]
        fit=solve_photo_attitude(image,camera,refs,gate_px=2.,shared_index=index,seed_catalog_limit=seed_limit)
        trials.append(dict(focal_px=camera.focal_px,basis=basis,status=fit["diagnostic"],seed_catalog_count=seed_limit,
            training_matches=len(fit["training_matches"]),withheld_matches=len(fit["withheld_matches"]),seed=fit["seed"]))
        if fit.get("seed") and fit["seed"]["status"]=="HYPOTHESIS_ONLY":
            from .radial_refinement import recover_radial
            recovered,diagnostic=recover_radial(camera,fit,refs,w,h)
            trials[-1]["radial_recovery"]=diagnostic
            if recovered is not None:
                refined,updated=recovered
                passed.append((refined,"LOCAL_RADIAL_RECOVERY",updated));break
        if fit["diagnostic"]=="WITHHELD_RESIDUAL_GATE_PASS":
            passed.append((camera,basis,fit));break
        if fit["diagnostic"] in ("AMBIGUOUS_HYPOTHESES","SEARCH_LIMIT","EXTRACTION_UNRESOLVED","INSUFFICIENT_SOLVER_SOURCES"):break
    report=dict(format_version=1,source_sha256=meta["sha256"],source=meta["source_name"],image_shape=list(image.shape),
        geometry=meta["analysis_geometry"],start_utc=start.isoformat(),end_utc=end.isoformat(),sample_utc=[t.isoformat() for t in samples],
        site=dict(latitude_deg=coords[0],longitude_deg=coords[1],height_m=coords[2]),direction_hint_deg=azimuth_deg,
        direction_tolerance_deg=tol,trials=trials,catalog=catalog.metadata,label_provenance=labels["provenance"] if labels else None,
        time_status="CALLER_WINDOW_UNVERIFIED",identity="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED",
        sampling_scope="DISCRETE_TIMES_NOT_CONTINUOUS_COVERAGE",seed_catalog_count=seed_limit,
        full_reference_count=len(refs),seed_scope="BRIGHTNESS_PROGRESSIVE_NOT_EXHAUSTIVE",stellar_gate_px=2.,focal_diagnostic=focal_diagnostic,exposure_s=exposure,
        satellite_sampling_scope=sat_scope,satellite_sample_utc=[t.isoformat() for t in sat_times],
        satellite_max_sample_gap_s=max(((b-a).total_seconds() for a,b in zip(sat_times,sat_times[1:])),default=None),astronomy={k:v for k,v in initial.items() if k!="stars"},items=[])
    if len(passed)!=1:
        report["status"]="AMBIGUOUS_SCALE_HYPOTHESES" if passed else focal_diagnostic["status"] if focal_diagnostic is not None and focal_diagnostic["status"]!="FOCAL_PROPOSAL_ONLY" else "ALIGNMENT_UNRESOLVED"
        return image,report
    camera,basis,fit=passed[0];rotation=np.asarray(fit["solution"]["rotation_camera_to_enu"])
    # The star field is fixed to the photo. At each hypothetical UTC rotate
    # its ENU model using only catalog directions, not a new image fit.
    by_id={r["id"]:r for r in refs};train_ids=[m["catalog_id"] for m in fit["training_matches"]]
    def vectors(rows,ids):
        return np.asarray([horizontal_to_enu(rows[i]["azimuth_deg"],rows[i]["altitude_deg"]) for i in ids])
    fixed=vectors(by_id,train_ids)
    from .catalog import Catalog
    train_catalog=Catalog(tuple(s for s in catalog.stars if s.id in set(train_ids)),catalog.metadata)
    def snapshot(t,full=True):
        sky=predict(catalog if full else train_catalog,t,*coords,max_stars=5000,allow_prediction=allow_prediction)
        rows={r["id"]:r for r in sky["stars"]};world=vectors(rows,train_ids)
        u,_,vt=np.linalg.svd(world.T@fixed);d=np.eye(3);d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
        matrix=u@d@vt@rotation
        center=enu_to_horizontal(matrix[:,2])
        az=center["azimuth_deg"]
        # Optical axis below the horizon can still include stars. Direction
        # hint only constrains azimuth; undefined zenith azimuth is not a match.
        match=azimuth_deg is None or (az is not None and abs((az-azimuth_deg+180)%360-180)<=tol)
        return t,matrix,center,match,rows
    snapshots=[snapshot(t) for t in samples]
    coarse_by_time={x[0]:x for x in snapshots}
    from .satellite_window import SCOPE as LONG_SCOPE
    long_window=sat_scope==LONG_SCOPE
    sat_snapshots=[] if long_window else [coarse_by_time[t] if t in coarse_by_time else snapshot(t,False) for t in sat_times]
    long_results={}
    if long_window:
        from .satellite_window import search
        # Include every projected catalog star as a rival even if the coarse
        # stellar horizon grid missed its visibility at a refined time.
        all_star_pixels=[]
        for r in refs:
            q=camera.ray_to_pixel(rotation.T@np.asarray(horizontal_to_enu(r["azimuth_deg"],r["altitude_deg"])))
            if q is not None and 0<=q[0]<w and 0<=q[1]<h:all_star_pixels.append((r["id"],*q))
        raw_sources=[SimpleNamespace(**s) for s in fit["point_sources"]]
        nonstellar=[(s.x,s.y) for s in raw_sources if not s.saturated and
            all(hypot(s.x-x,s.y-y)>5. for _,x,y in all_star_pixels)]
        for sat,digest,row in sat_records:
            long_results[sat.satnum]=search(sat,sat_times,len(sat_records),nonstellar,
                train_catalog,train_ids,fixed,rotation,camera,coords,w,h,azimuth_deg,tol,allow_prediction)
        # All satellites share the coarse sky grid. Refined times may differ.
        direction_by_time={r["utc"]:r for _,dirs,_ in long_results.values() for r in dirs}
        report["satellite_direction_samples"]=list(sorted(direction_by_time.values(),key=lambda r:r["utc"]))
        report["satellite_long_window"]=dict(coarse_total=sum(v[2]["coarse_count"] for v in long_results.values()),
            refined_total=sum(v[2]["refined_count"] for v in long_results.values()),
            any_refinement_truncated=any(v[2]["refinement"]["truncated"] for v in long_results.values()),
            coverage="NOT_CONTINUOUS")
    if not long_window:report['satellite_direction_samples']=[dict(utc=t.isoformat(),**center,compatible=ok) for t,_,center,ok,_ in sat_snapshots]
    report["direction_samples"]=[dict(utc=t.isoformat(),**center,compatible=ok) for t,_,center,ok,_ in snapshots]
    eligible=[x for x in snapshots if x[3]]
    if not eligible:
        # A fine satellite-time sample can satisfy a direction hint that the
        # coarse stellar time grid missed. Obtain full star directions there.
        fine=next((x for x in sat_snapshots if x[3]),None)
        if fine is None and long_window:
            d=next((d for d in report["satellite_direction_samples"] if d["compatible"]),None)
            if d is not None:fine=snapshot(_utc(d["utc"]))
        if fine is None:report["status"]="NO_COMPATIBLE_SAMPLED_DIRECTION";return image,report
        eligible=[snapshot(fine[0])]
    report.update(status="CANDIDATE_LIST_AVAILABLE",model=dict(camera=asdict(camera),basis=basis),
        alignment=fit["solution"],reference_time_utc=middle.isoformat(),direction_sampling="COARSE_NOT_TIME_ESTIMATE")
    def pixel(row,matrix,require_horizon=True):
        if row.get("status")!="PREDICTED" or require_horizon and row["altitude_deg"]<0:return None
        p=camera.ray_to_pixel(matrix.T@np.asarray(horizontal_to_enu(row["azimuth_deg"],row["altitude_deg"])))
        return list(map(float,p)) if p is not None and 0<=p[0]<w and 0<=p[1]<h else None
    names=labels["names"] if labels else {}
    predicted=[]
    for r in refs:
        # At least one compatible sampled time has the star above horizon.
        if not any(rows[r["id"]]["altitude_deg"]>=0 for _,_,_,_,rows in eligible):continue
        p=pixel(r,rotation,False)
        if p is not None:predicted.append(PredictedPoint(r["id"],*p,r["azimuth_deg"],r["altitude_deg"]))
    sources=[SimpleNamespace(**s) for s in fit["point_sources"]]
    matches={m["catalog_id"]:m for m in associate(sources,predicted,2.)["matches"]}
    stellar={p.id:p for p in predicted};items=[]
    for p in predicted:
        m=matches.get(p.id)
        items.append(dict(key="STAR:"+p.id,kind="STAR",name=names.get(p.id,p.id),
            status="GEOMETRIC_POINT_CANDIDATE" if m else "PREDICTED_ONLY",points=[[p.x,p.y]],segments=[],
            detected_points=[[sources[m["source_index"]].x,sources[m["source_index"]].y]] if m else [],
            source_index=m["source_index"] if m else None))
    # Unknown exact UTC: body/satellite positions only at sampled times.
    moving={}
    for t,matrix,_,_,_ in eligible:
        solar=solar_system(t,*coords,bodies=tuple(b for b in BODIES if b!="sun"),allow_prediction=allow_prediction)
        for b in solar["bodies"]:
            key="BODY:"+b["name"];p=pixel(dict(b,status="PREDICTED"),matrix)
            moving.setdefault(key,dict(kind="BODY",name=b["name"].capitalize(),samples=[]))["samples"].append(dict(utc=t.isoformat(),pixel_xy=p,status="PREDICTED" if p else "OUTSIDE_SAMPLED_VIEW"))
    for sat,digest,row in sat_records:
        from .satellite import satellite_direction
        key="SATELLITE:"+str(sat.satnum)
        obj=moving[key]=dict(kind="SATELLITE",name=row["name"],samples=[],tle_sha256=digest,source=row["source"],sampling_scope=sat_scope,point_eligible=True)
        if long_window:
            obj["samples"],_,obj["window_search"]=long_results[sat.satnum]
            # A truncated proposal set must not yield a selected candidate.
            obj["window_budget_unresolved"]=report["satellite_long_window"]["any_refinement_truncated"]
        for t,matrix,_,compatible,_ in sat_snapshots:
            if not compatible:
                obj["samples"].append(dict(utc=t.isoformat(),pixel_xy=None,status="DIRECTION_HINT_MISMATCH"));continue
            b=satellite_direction(sat,t,*coords,allow_prediction=allow_prediction);p=pixel(b,matrix)
            status=b["status"] if b["status"]!="PREDICTED" else "PREDICTED" if p is not None else "OUTSIDE_SAMPLED_VIEW"
            obj["samples"].append(dict(utc=t.isoformat(),pixel_xy=p,status=status,tle_age_days=b.get("tle_age_days"),iers_sha256=b.get("iers_sha256")))
        if exposure is not None and sat_snapshots and sat_snapshots[0][3]:
            # Caller midpoint and fixed camera during exposure assumed.
            t,matrix,*_=sat_snapshots[0]
            path=[]
            for frac in (-.5,-.25,0,.25,.5):
                b=satellite_direction(sat,t+timedelta(seconds=exposure*frac),*coords,allow_prediction=allow_prediction)
                path.append(pixel(b,matrix))
            obj["exposure_path_px"]=path if all(p is not None for p in path) else None
            obj["point_eligible"]=obj["exposure_path_px"] is not None and max(hypot(p[0]-path[2][0],p[1]-path[2][1]) for p in path)<=2.5
    from .discovery_motion import associate_moving,local_precision_evidence
    # Only explicit fixed pinhole scale and exact exposure/time may use
    # tighter geometric separation. No automatic scale/radial model selection.
    precision=None
    if _allow_tight_satellite and start==end and exposure is not None and sat_records and basis=="CALLER_HORIZONTAL_FOV":
        precision=local_precision_evidence(sources,stellar,fit["training_matches"],fit["withheld_matches"])
    conflict_stellar=dict(stellar)
    if long_window:
        conflict_stellar.update({key:SimpleNamespace(x=x,y=y) for key,x,y in all_star_pixels})
    moving_items=associate_moving(items,moving,sources,conflict_stellar,sample_scope="EXACT_CALLER_TIME" if start==end else "UNKNOWN_TIME_WINDOW",precision=precision)
    if exposure is not None and sat_records:
        from .photo_streaks import extract_streaks
        from .discovery_motion import associate_trails
        line_extraction=extract_streaks(image)
        associate_trails(moving_items,line_extraction,gate=5.)
        report["line_extraction"]=line_extraction
        report["exposure_assumption"]="CALLER_MIDPOINT_AND_FIXED_CAMERA_UNVERIFIED"
    groups={}
    for e in labels["segments"] if labels else []:
        if e["a"] in stellar and e["b"] in stellar:
            a,b=stellar[e["a"]],stellar[e["b"]]
            groups.setdefault(e["name"],[]).append((e["a"],e["b"],[[a.x,a.y],[b.x,b.y]]))
    matched={i["key"][5:] for i in items if i["source_index"] is not None}
    for name,edges in sorted(groups.items()):
        ids={k for a,b,_ in edges for k in (a,b)}
        supported=sum(a in matched and b in matched for a,b,_ in edges)
        items.append(dict(key="CONSTELLATION:"+name,kind="CONSTELLATION",name=name,
            status="PATTERN_CANDIDATE" if supported else "PREDICTED_PATTERN_ONLY",
            points=[[stellar[i].x,stellar[i].y] for i in sorted(ids)],segments=[e[2] for e in edges],
            detected_points=[],matched_star_count=len(ids&matched),supported_segment_count=supported,
            pattern_edges=[dict(a=a,b=b,points=xy,supported=a in matched and b in matched) for a,b,xy in edges]))
    # Keep every supplied satellite in diagnostics, even if no sampled pass.
    # Only in-view solar bodies belong in the discovery list.
    report["moving_diagnostics"]=moving_items
    items.extend(x for x in moving_items if x["points"] or x["kind"]=="SATELLITE")
    report["items"]=sorted(items,key=lambda a:(a["kind"],a["name"].casefold(),a["key"]))
    report["satellite_catalog_scope"]="LOCAL_TLE_LIST_ONLY";report["moving_object_identity"]="NOT_ESTABLISHED"
    return image,report

def render_selection(image,report,keys):
    import cv2
    selected=set(keys)
    if not selected<={i["key"] for i in report["items"]}:raise ValueError("unknown selection")
    out=cv2.cvtColor(image,cv2.COLOR_GRAY2BGR) if image.ndim==2 else image.copy()
    def xy(p):return tuple(map(round,p))
    for item in report["items"]:
        if item["key"] not in selected:continue
        for a,b in item["segments"]:cv2.line(out,xy(a),xy(b),(255,180,0),2,cv2.LINE_AA)
        for p in item["points"]:cv2.circle(out,xy(p),8,(255,180,0),2)
        for p in item["detected_points"]:cv2.drawMarker(out,xy(p),(0,255,255),cv2.MARKER_CROSS,13,2)
        for a,b in item.get("detected_segments",[]):cv2.line(out,xy(a),xy(b),(0,255,255),2,cv2.LINE_AA)
    return out
