"""Local catalog-bound display names and user-declared constellation segments."""
from hashlib import sha256
from pathlib import Path
from .verify import strict_json,_regular

def load_labels(path,catalog):
    with _regular(Path(path)).open("rb") as f:raw=f.read(1024*1024+1)
    if len(raw)>1024*1024:raise ValueError("label file exceeds byte limit")
    obj=strict_json(raw)
    keys={"format_version","catalog_sha256","source","license","names","segments"}
    if not isinstance(obj,dict) or set(obj)!=keys or type(obj["format_version"]) is not int or obj["format_version"]!=1:
        raise ValueError("invalid label envelope")
    if obj["catalog_sha256"]!=catalog.metadata["sha256"]:raise ValueError("label catalog SHA mismatch")
    def label(v,limit=128):
        if not isinstance(v,str) or not v.strip() or len(v)>limit or any(not c.isprintable() for c in v):raise ValueError("invalid label text")
        return v
    label(obj["source"],512);label(obj["license"],512)
    ids={s.id for s in catalog.stars}
    names=obj["names"];segments=obj["segments"]
    if not isinstance(names,dict) or len(names)>10000 or not isinstance(segments,list) or len(segments)>2000:raise ValueError("label count limit")
    for key,value in names.items():
        if key not in ids:raise ValueError("unknown named catalog ID")
        label(value)
    seen=set()
    for s in segments:
        if not isinstance(s,dict) or set(s)!={"name","a","b"}:raise ValueError("invalid segment")
        label(s["name"])
        a,b=s["a"],s["b"]
        if not isinstance(a,str) or not isinstance(b,str) or a not in ids or b not in ids or a==b:raise ValueError("invalid segment endpoints")
        key=(s["name"],*sorted((a,b)))
        if key in seen:raise ValueError("duplicate segment")
        seen.add(key)
    return dict(names=names,segments=segments,provenance=dict(sha256=sha256(raw).hexdigest(),
        catalog_sha256=obj["catalog_sha256"],source=obj["source"],license=obj["license"],license_status="DECLARED_NOT_VERIFIED",
        constellation_definition="CALLER_SUPPLIED_SEGMENTS_NOT_OFFICIAL_BOUNDARIES"))

def display_predictions(camera,orientation,report,stars,bodies,labels,width,height,*,gate_px=5.):
    """Predictions only, with tentative stellar associations separate."""
    import numpy as np
    from math import isfinite
    from .optics import horizontal_to_enu
    if not 0<gate_px<=20 or not isfinite(gate_px) or len(stars)>10000 or len(bodies)>9:raise ValueError("display bounds")
    fit=report.get("solution")
    fitted=report.get("diagnostic")=="WITHHELD_RESIDUAL_GATE_PASS" and fit is not None
    if fitted:
        matrix=np.asarray(fit["rotation_camera_to_enu"],float)
        if matrix.shape!=(3,3) or not np.isfinite(matrix).all() or not np.allclose(matrix.T@matrix,np.eye(3),atol=1e-8,rtol=0) or abs(np.linalg.det(matrix)-1)>1e-8:raise ValueError("invalid fitted rotation")
        inverse=lambda ray:matrix.T@ray
    else:inverse=orientation.enu_to_camera
    names=labels["names"] if labels else {}
    def project(row,kind,key,name):
        az,alt=row["azimuth_deg"],row["altitude_deg"]
        ray=horizontal_to_enu(az,alt)
        pixel=None;status="BELOW_HORIZON"
        if alt>=0:
            p=camera.ray_to_pixel(inverse(ray))
            status="OUT_OF_FOV"
            if p is not None and 0<=p[0]<width and 0<=p[1]<height:
                pixel=list(map(float,p));status="PREDICTED"
        return dict(kind=kind,id=key,name=name,azimuth_deg=az,altitude_deg=alt,pixel_xy=pixel,status=status,
                    identification="NOT_ESTABLISHED")
    stellar=[project(s,"STAR",s["id"],names.get(s["id"],s["id"])) for s in stars]
    if len({s["id"] for s in stellar})!=len(stellar):raise ValueError("duplicate star IDs")
    planets=[project(b,"SOLAR_SYSTEM",b["name"],b["name"].capitalize()) for b in bodies]
    # No planet-to-point matching; extended disks and catalog confusion unresolved.
    # Re-association includes ALL predicted stars, not just the named subset.
    from .matching import associate,PredictedPoint
    from types import SimpleNamespace
    visible=[s for s in stellar if s["pixel_xy"] is not None]
    predicted=[PredictedPoint(s["id"],*s["pixel_xy"],s["azimuth_deg"],s["altitude_deg"]) for s in visible]
    sources=[SimpleNamespace(**s) for s in report["point_sources"]]
    association=associate(sources,predicted,gate_px)
    from math import hypot
    solar_pixels=[b["pixel_xy"] for b in planets if b["pixel_xy"] is not None]
    blocked={i for i,s in enumerate(sources) if any(hypot(s.x-p[0],s.y-p[1])<=gate_px for p in solar_pixels)}
    candidates={m["catalog_id"]:m for m in association["matches"] if m["source_index"] not in blocked}
    blocked_matches=len(association["matches"])-len(candidates)
    for s in stellar:
        m=candidates.get(s["id"])
        s["association_candidate"]=dict(source_index=m["source_index"],residual_px=m["residual_px"],status="ASSOCIATION_CANDIDATE") if m else None
        s["association_status"]="ASSOCIATION_CANDIDATE" if m else "NO_UNIQUE_ASSOCIATION_NOT_A_NONDETECTION" if s["pixel_xy"] is not None else "NOT_ATTEMPTED"
    by_id={s["id"]:s for s in stellar}
    segments=[]
    for edge in labels["segments"] if labels else []:
        a,b=by_id.get(edge["a"]),by_id.get(edge["b"])
        # No inferred endpoints from truncated catalog, no projection of long
        # great-circle arcs. This is explicitly a straight raster chord.
        endpoints=[a["pixel_xy"],b["pixel_xy"]] if a and b and a["pixel_xy"] is not None and b["pixel_xy"] is not None else None
        segments.append(dict(edge,pixel_endpoints=endpoints,status="PREDICTED_RASTER_CHORD" if endpoints else "ENDPOINT_UNAVAILABLE"))
    return dict(model_basis="FITTED_MODEL_NOT_CALIBRATED" if fitted else "PRIOR_MODEL_NOT_CALIBRATED",
        stars=stellar,solar_system=planets,constellation_segments=segments,
        label_provenance=labels["provenance"] if labels else None,stellar_association_gate_px=gate_px,
        ambiguous_sources=association["ambiguous_sources"],solar_system_conflicted_star_matches=blocked_matches,
        detected_points=[dict(x=s.x,y=s.y,saturated=s.saturated) for s in sources],solar_system_association="NOT_ATTEMPTED",
        identification_status="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")

def render_named(image,display):
    """ASCII-only raster labels; exact Unicode names remain in JSON."""
    import cv2,numpy as np
    if image.dtype!=np.uint8 or image.ndim not in (2,3):raise ValueError("invalid named overlay image")
    out=cv2.cvtColor(image,cv2.COLOR_GRAY2BGR) if image.ndim==2 else image.copy()
    h,w=out.shape[:2]
    def xy(p):return min(w-1,max(0,round(p[0]))),min(h-1,max(0,round(p[1])))
    for e in display["constellation_segments"]:
        if e["pixel_endpoints"] is not None:
            cv2.line(out,*map(xy,e["pixel_endpoints"]),(170,170,170),1)
    for p in display["detected_points"]:
        cv2.drawMarker(out,xy((p["x"],p["y"])),(0,255,255),cv2.MARKER_CROSS,7,1)
    occupied=[];drawn=0;constellation_drawn=0
    def draw_label(text,x,y,color):
        nonlocal drawn
        if drawn>=120:return False
        (tw,th),baseline=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.35,1)
        left=x+8;top=y-th-3;right=left+tw;bottom=y+baseline
        if top<32 or right>=w or bottom>=h or any(left<r and right>l and top<b and bottom>t for l,t,r,b in occupied):return False
        cv2.putText(out,text,(left,y-3),cv2.FONT_HERSHEY_SIMPLEX,.35,color,1,cv2.LINE_AA)
        occupied.append((left,top,right,bottom));drawn+=1
        return True
    # Bound label drawing; all predictions remain in report.
    for s in display["solar_system"]+display["stars"]:
        if s["pixel_xy"] is None:continue
        x,y=xy(s["pixel_xy"]);color=(255,180,0) if s["kind"]=="STAR" else (255,120,255)
        cv2.circle(out,(x,y),7,color,1)
        match=s.get("association_candidate")
        if match is not None:
            point=display["detected_points"][match["source_index"]]
            cv2.line(out,(x,y),xy((point["x"],point["y"])),(0,180,0),1)
        name=s["name"] if s["name"].isascii() else s["id"] if s["id"].isascii() else "ID"
        text=("?" if s.get("association_candidate") else "P:")+name[:32]
        draw_label(text,x,y,color)
    # One text anchor per caller-defined group, on its longest visible chord;
    # never imply a constellation boundary or an official center.
    from math import hypot
    groups={}
    for e in display["constellation_segments"]:
        if e["pixel_endpoints"] is None:continue
        a,b=e["pixel_endpoints"];length=hypot(a[0]-b[0],a[1]-b[1])
        if e["name"] not in groups or length>groups[e["name"]][0]:groups[e["name"]]=(length,a,b)
    for name,(_,a,b) in sorted(groups.items()):
        if not name.isascii():continue
        x,y=xy(((a[0]+b[0])/2,(a[1]+b[1])/2))
        if draw_label("C:"+name[:30],x,y,(170,170,170)):constellation_drawn+=1
    cv2.putText(out,"P: PREDICTED / CROSS: DETECTED / ?: CANDIDATE",(4,13),cv2.FONT_HERSHEY_SIMPLEX,.32,(255,255,255),1)
    cv2.putText(out,"NOT CALIBRATED",(4,27),cv2.FONT_HERSHEY_SIMPLEX,.4,(0,200,255),1)
    return out,dict(labels_drawn=drawn,constellation_labels_drawn=constellation_drawn,label_limit=120,unicode_names="JSON_ONLY",collision_policy="OMIT_OVERLAPPING_LABELS")
