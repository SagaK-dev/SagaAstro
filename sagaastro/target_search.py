"""Search multiple independent photographs for explicit astronomical targets.

Offline, bounded, per-image prior-guided alignment; never confirmed identity.
"""
from pathlib import Path
from hashlib import sha256,file_digest
from datetime import timedelta
from math import hypot,isfinite
from dataclasses import asdict
from .verify import strict_json,_regular,_json
from .astronomy import _utc
from .plate import diagnose
from .catalog import load_catalog,predict
from .sky_labels import load_labels
from .optics import Orientation,horizontal_to_enu
from .distortion import DistortedCamera
from .ephemeris import BODIES,solar_system
from .photo_input import load_photo
from .photo_streaks import extract_streaks
from .events import write_json

def read_config(path):
    with _regular(Path(path)).open("rb") as f:raw=f.read(262145)
    if len(raw)>262144:raise ValueError("search config exceeds 256 KiB")
    obj=strict_json(raw)
    if not isinstance(obj,dict) or set(obj)!={"format_version","site","catalog","manifest","labels","gaia","allow_prediction","gate_px","targets","photos"} or type(obj["format_version"]) is not int or obj["format_version"]!=1:
        raise ValueError("invalid target-search configuration")
    return obj,sha256(raw).hexdigest()

def number(v,lo,hi):
    if type(v) not in (int,float) or not isfinite(v) or not lo<=v<=hi:raise ValueError("invalid numeric option")
    return float(v)

def project(camera,inverse,direction,w,h):
    if direction["status"]!="PREDICTED":return dict(status=direction["status"],pixel_xy=None)
    if direction["altitude_deg"]<0:return dict(status="BELOW_HORIZON",pixel_xy=None)
    if inverse is None:return dict(status="ALIGNMENT_UNRESOLVED",pixel_xy=None)
    p=camera.ray_to_pixel(inverse(horizontal_to_enu(direction["azimuth_deg"],direction["altitude_deg"])))
    if p is None or not 0<=p[0]<w or not 0<=p[1]<h:return dict(status="OUT_OF_FOV",pixel_xy=None)
    return dict(status="PREDICTED",pixel_xy=list(map(float,p)))

def distance(a,b):return hypot(a[0]-b[0],a[1]-b[1])

def point_matches(pixel,sources,gate):
    return [i for i,s in enumerate(sources) if distance(pixel,(s["x"],s["y"]))<=gate]

def chord_error(a,b,p):
    dx,dy=b[0]-a[0],b[1]-a[1];length=hypot(dx,dy)
    if not length:return distance(a,p)
    return abs(dx*(a[1]-p[1])-dy*(a[0]-p[0]))/length

def line_matches(path,lines,gate):
    a,b=path[0],path[-1]
    return [i for i,l in enumerate(lines) if not l["edge_touching"] and min(
        max(distance(a,l["axis_endpoints_xy"][0]),distance(b,l["axis_endpoints_xy"][1])),
        max(distance(b,l["axis_endpoints_xy"][0]),distance(a,l["axis_endpoints_xy"][1])))<=gate]

def search(config_path,destination):
    import numpy as np,cv2
    cfg,chash=read_config(config_path);base=Path(config_path).resolve().parent;inputs={}
    def locate(name):
        if not isinstance(name,str) or not name or len(name)>1024:raise ValueError("invalid relative file path")
        p=Path(name)
        if p.is_absolute() or p.drive or ".." in p.parts:raise ValueError("relative input paths required")
        p=(base/p).resolve(strict=True)
        if not p.is_relative_to(base):raise ValueError("input escapes config directory")
        p=_regular(p);key=p.relative_to(base).as_posix()
        if p.stat().st_size>128*1024*1024:raise ValueError("input byte limit exceeded")
        with p.open("rb") as f:h=file_digest(f,"sha256").hexdigest()
        if key in inputs and inputs[key]!=h:raise ValueError("input changed")
        inputs[key]=h
        return p
    site=cfg["site"]
    if not isinstance(site,dict) or set(site)!={"latitude_deg","longitude_deg","height_m"}:raise ValueError("explicit site required")
    coords=(number(site["latitude_deg"],-90,90),number(site["longitude_deg"],-180,180),number(site["height_m"],-12000,100000))
    if type(cfg["gaia"]) is not bool or type(cfg["allow_prediction"]) is not bool:raise ValueError("invalid astronomy policy")
    gate=number(cfg["gate_px"],.5,20)
    cp,mp=locate(cfg["catalog"]),locate(cfg["manifest"])
    if cfg["gaia"]:
        from .gaia import load_gaia
        cat=load_gaia(cp,mp)
    else:cat=load_catalog(cp,mp)
    if len(cat.stars)>10000:raise ValueError("search requires local catalog subset <=10000 stars")
    names=load_labels(locate(cfg["labels"]),cat) if cfg["labels"] is not None else None
    if not isinstance(cfg["targets"],list) or not 1<=len(cfg["targets"])<=16:raise ValueError("1–16 explicit targets required")
    targets=[];satellites={};ids=set();star_ids={s.id for s in cat.stars}
    for item in cfg["targets"]:
        if not isinstance(item,dict):raise ValueError("invalid target")
        kind=item.get("kind")
        if kind=="STAR" and set(item)=={"kind","id"}:
            key=item["id"]
            if not isinstance(key,str):raise ValueError("invalid star ID/name")
            if key not in star_ids:
                matches=[k for k,v in (names["names"] if names else {}).items() if v.casefold()==key.casefold()]
                if len(matches)!=1:raise ValueError("unknown or ambiguous star name")
                key=matches[0]
            name=(names["names"] if names else {}).get(key,key)
        elif kind=="BODY" and set(item)=={"kind","id"} and item["id"] in BODIES:key=name=item["id"]
        elif kind=="SATELLITE" and set(item)=={"kind","name","line1","line2","source"}:
            from .satellite import load_tle
            sat,h=load_tle(item["line1"],item["line2"]);key=str(sat.satnum);name=item["name"]
            if not isinstance(name,str) or not 1<=len(name)<=128 or not isinstance(item["source"],str) or not 1<=len(item["source"])<=512:raise ValueError("TLE name/source required")
            satellites[key]=(sat,h,item["source"])
        else:raise ValueError("unsupported target")
        uid=kind+":"+key
        if uid in ids:raise ValueError("duplicate target")
        ids.add(uid);targets.append(dict(key=uid,kind=kind,id=key,name=name))
    if not isinstance(cfg["photos"],list) or not 2<=len(cfg["photos"])<=16:raise ValueError("2–16 photographs required")
    photos=[];seen=set();seen_hashes=set();last=None
    for item in cfg["photos"]:
        if not isinstance(item,dict) or set(item)!={"file","model","utc_mid","exposure_s","black","white"}:raise ValueError("photo needs path, model, midpoint UTC and exposure")
        path,model=locate(item["file"]),locate(item["model"]);t=_utc(item["utc_mid"])
        if path in seen or (last is not None and t<=last):raise ValueError("distinct photos in increasing UTC order required")
        digest=inputs[path.relative_to(base).as_posix()]
        if digest in seen_hashes:raise ValueError("duplicate photo bytes")
        seen.add(path);seen_hashes.add(digest);last=t
        exp=number(item["exposure_s"],.000001,30) if item["exposure_s"] is not None else None
        photos.append((item,path,model,t,exp))
    target_stars={x["id"] for x in targets if x["kind"]=="STAR"}
    body_ids=tuple(x["id"] for x in targets if x["kind"]=="BODY")
    root=Path(destination);root.mkdir(parents=True,exist_ok=False)
    frames=[];total_output=0
    for index,(item,path,model,t,exp) in enumerate(photos):
        image,meta=load_photo(path,black=item["black"],white=item["white"])
        if meta["pixel_frame"] not in ("ENCODED_RASTER_UNROTATED","FITS_ARRAY_ROW_ZERO_UNFLIPPED"):raise ValueError("unverified decoder raster not supported for target search")
        if meta["sha256"]!=inputs[path.relative_to(base).as_posix()]:raise ValueError("photo changed")
        with model.open("rb") as f:raw=f.read(65537)
        if len(raw)>65536 or sha256(raw).hexdigest()!=inputs[model.relative_to(base).as_posix()]:raise ValueError("model size/hash mismatch")
        m=strict_json(raw)
        if set(m)!={"camera","orientation"}:raise ValueError("invalid model")
        camera=DistortedCamera(**m["camera"]);orientation=Orientation(**m["orientation"]) if m["orientation"] is not None else None;h,w=image.shape[:2]
        if not 0<=camera.cx<w or not 0<=camera.cy<h:raise ValueError("principal point outside raster")
        prediction=predict(cat,t,*coords,max_stars=10000,allow_prediction=cfg["allow_prediction"])
        allstars=prediction["stars"]
        ref=[s for s in allstars if s["id"] not in target_stars and s["altitude_deg"]>=0]
        if orientation is None:
            from .photo_attitude import solve_photo_attitude
            fit=solve_photo_attitude(image,camera,ref,gate_px=gate)
        else:fit=diagnose(image,camera,orientation,ref,gate_px=gate)
        good=fit["diagnostic"]=="WITHHELD_RESIDUAL_GATE_PASS"
        inverse=(lambda ray:np.asarray(fit["solution"]["rotation_camera_to_enu"]).T@ray) if good else orientation.enu_to_camera if orientation is not None else None
        sources=fit["point_sources"];extraction=fit["extraction"];lines=extract_streaks(image) if satellites else None
        def proj(d):return project(camera,inverse,d,w,h)
        stellar={s["id"]:dict(s,status="PREDICTED") for s in allstars}
        solar=solar_system(t,*coords,bodies=body_ids,allow_prediction=cfg["allow_prediction"]) if body_ids else None
        bodies={s["name"]:s for s in solar["bodies"]} if solar else {}
        reference_pixels=[p["pixel_xy"] for s in ref if (p:=proj(s))["pixel_xy"] is not None]
        rows=[]
        for target in targets:
            kind,key=target["kind"],target["id"]
            orbit=None;path_pixels=None;sampled=None
            if kind=="STAR":direction=stellar[key]
            elif kind=="BODY":direction=bodies[key]
            else:
                from .satellite import satellite_direction
                sat,digest,source=satellites[key]
                direction=satellite_direction(sat,t,*coords,allow_prediction=cfg["allow_prediction"])
                orbit=dict(tle_sha256=digest,source=source,midpoint=direction)
                if exp is not None and direction["status"]=="PREDICTED":
                    samples=[satellite_direction(sat,t+timedelta(seconds=exp*f),*coords,allow_prediction=cfg["allow_prediction"]) for f in (-.5,-.25,0,.25,.5)]
                    sampled=[proj(d) for d in samples]
                    if all(p["pixel_xy"] is not None for p in sampled):path_pixels=[p["pixel_xy"] for p in sampled]
                    orbit["exposure_samples"]=[dict(status=d["status"],azimuth_deg=d.get("azimuth_deg"),altitude_deg=d.get("altitude_deg")) for d in samples]
            pos=proj(direction)
            row=dict(**target,prediction=pos,direction=direction,orbit=orbit,exposure_path_px=path_pixels,
                status=pos["status"],candidate=None,identity="NOT_ESTABLISHED")
            if pos["pixel_xy"] is not None:
                if not good:row["status"]="ALIGNMENT_UNRESOLVED"
                elif extraction["status"]!="POINT_SOURCE_CANDIDATES" or extraction["truncated"]:row["status"]="EXTRACTION_UNRESOLVED"
                elif kind=="SATELLITE" and (exp is None or path_pixels is None):row["status"]="EXPOSURE_PATH_UNRESOLVED"
                elif path_pixels is not None and max(distance(path_pixels[2],p) for p in path_pixels)>gate/2:
                    if distance(path_pixels[0],path_pixels[-1])<15 or max(chord_error(path_pixels[0],path_pixels[-1],p) for p in path_pixels)>gate/2 or lines["truncated"] or lines["status"]!="LINEAR_FEATURE_CANDIDATES":
                        row["status"]="EXPOSURE_PATH_UNRESOLVED"
                    else:
                        hits=line_matches(path_pixels,lines["candidates"],gate)
                        row["status"]="NO_UNIQUE_LINE_CANDIDATE"
                        if len(hits)==1:row["candidate"]=dict(kind="LINE",index=hits[0],feature=lines["candidates"][hits[0]]);row["status"]="GEOMETRIC_CANDIDATE"
                        elif hits:row["status"]="AMBIGUOUS"
                else:
                    hits=point_matches(pos["pixel_xy"],sources,gate)
                    row["status"]="NO_UNIQUE_POINT_CANDIDATE"
                    if len(hits)==1:
                        i=hits[0];s=sources[i];p=(s["x"],s["y"])
                        if s["saturated"] or any(distance(p,r)<=gate for r in reference_pixels):row["status"]="AMBIGUOUS"
                        else:row["candidate"]=dict(kind="POINT",index=i,source=s,residual_px=distance(p,pos["pixel_xy"]));row["status"]="GEOMETRIC_CANDIDATE"
                    elif hits:row["status"]="AMBIGUOUS"
            rows.append(row)
        # Competing selected target predictions or shared detected features.
        for r in rows:
            candidate=r["candidate"]
            if candidate is None:continue
            conflicts=[]
            for other in rows:
                if other is r:continue
                oc=other["candidate"];p=other["prediction"]["pixel_xy"]
                if oc is not None and (oc["kind"],oc["index"])==(candidate["kind"],candidate["index"]):conflicts.append(other["key"])
                elif candidate["kind"]=="POINT" and p is not None and distance(p,(candidate["source"]["x"],candidate["source"]["y"]))<=gate:conflicts.append(other["key"])
                elif candidate["kind"]=="LINE" and other["exposure_path_px"] is not None and line_matches(other["exposure_path_px"],[candidate["feature"]],gate):conflicts.append(other["key"])
            r["conflicts"]=conflicts
        for r in rows:
            if r.get("conflicts"):r["candidate"]=None;r["status"]="AMBIGUOUS"
        out=cv2.cvtColor(image,cv2.COLOR_GRAY2BGR) if image.ndim==2 else image.copy()
        for j,r in enumerate(rows,1):
            p=r["prediction"]["pixel_xy"]
            if p is None:continue
            xy=lambda p:(round(p[0]),round(p[1]))
            cv2.circle(out,xy(p),8,(255,150,0),1)
            cv2.putText(out,f"P{j}",xy(p),cv2.FONT_HERSHEY_SIMPLEX,.4,(255,150,0),1)
            if r["exposure_path_px"] is not None:
                for a,b in zip(r["exposure_path_px"],r["exposure_path_px"][1:]):cv2.line(out,xy(a),xy(b),(255,150,0),1)
            c=r["candidate"]
            if c and c["kind"]=="POINT":cv2.drawMarker(out,xy((c["source"]["x"],c["source"]["y"])),(0,255,255),cv2.MARKER_CROSS,11,1)
            elif c:cv2.line(out,*map(xy,c["feature"]["axis_endpoints_xy"]),(0,255,255),2)
        cv2.putText(out,"P=prediction / yellow=candidate / NOT IDENTIFIED",(4,15),cv2.FONT_HERSHEY_SIMPLEX,.4,(0,200,255),1)
        ok,encoded=cv2.imencode(".png",out)
        if not ok:raise OSError("overlay encoding failed")
        data=encoded.tobytes();total_output+=len(data)
        if total_output>512*1024*1024:raise ValueError("overlay byte budget exceeded")
        filename=f"photo-{index+1:03d}.png"
        with (root/filename).open("xb") as f:f.write(data)
        frames.append(dict(index=index,source=item["file"],source_sha256=meta["sha256"],model=item["model"],utc_mid=t.isoformat(),
            exposure_s=exp,image_shape=list(image.shape),alignment=fit["diagnostic"],alignment_solution=fit["solution"],alignment_method=fit["method"],
            attitude_search={k:v for k,v in fit.items() if k not in ("point_sources","solution","extraction")} if orientation is None else None,
            reference_target_stars_excluded=sorted(target_stars),point_extraction=extraction,targets=rows,
            overlay=dict(file=filename,bytes=len(data),sha256=sha256(data).hexdigest()),
            astronomy={k:v for k,v in prediction.items() if k!="stars"}))
    for name,digest in inputs.items():
        with _regular(base/name).open("rb") as f:
            if file_digest(f,"sha256").hexdigest()!=digest:raise ValueError("input changed during search")
    if read_config(config_path)[1]!=chash:raise ValueError("configuration changed")
    summary=[]
    for j,target in enumerate(targets):
        candidates=[f["index"] for f in frames if f["targets"][j]["status"]=="GEOMETRIC_CANDIDATE"]
        summary.append(dict(**target,candidate_photos=candidates,candidate_count=len(candidates),
            status="REPEATED_GEOMETRIC_CANDIDATES" if len(candidates)>=2 else "SINGLE_GEOMETRIC_CANDIDATE" if candidates else "NO_GEOMETRIC_CANDIDATE",
            identity="NOT_ESTABLISHED"))
    report=dict(format_version=1,method="PER_PHOTO_TARGET_SEARCH_V2",configuration_sha256=chash,input_sha256=inputs,
        target_summary=summary,photos=frames,gate_px=gate,site=site,time_status="CALLER_SUPPLIED_MIDPOINT_UNVERIFIED",
        identity="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED",catalog_completeness="LOCAL_SUBSET_NOT_VERIFIED")
    write_json(root/"search-report.json",report);return report

def verify_search(config_path,directory):
    import tempfile
    root=Path(directory)
    try:
        if root.is_symlink() or not root.is_dir():raise ValueError("unsafe search root")
        report=_json(root/"search-report.json")
        if report.get("format_version")!=1 or not isinstance(report.get("photos"),list) or not 2<=len(report["photos"])<=16:raise ValueError("invalid report envelope")
        if {p.name for p in root.iterdir()}!={"search-report.json",*(f"photo-{i:03d}.png" for i in range(1,len(report["photos"])+1))}:raise ValueError("unexpected output files")
        for i,f in enumerate(report["photos"],1):
            o=f["overlay"];name=f"photo-{i:03d}.png"
            if o["file"]!=name:raise ValueError("overlay path mismatch")
            with _regular(root/name).open("rb") as h:digest=file_digest(h,"sha256").hexdigest()
            if digest!=o["sha256"] or (root/name).stat().st_size!=o["bytes"]:raise ValueError("overlay hash mismatch")
        with tempfile.TemporaryDirectory() as tmp:
            expected=search(config_path,Path(tmp)/"recomputed")
        if expected!=report:raise ValueError("report does not reproduce in current environment")
        return dict(status="CONSISTENT",recomputed=True,scientific_validity="NOT_ESTABLISHED")
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ImportError) as e:return dict(status="INCONSISTENT",error=str(e))

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("config",type=Path);p.add_argument("output",type=Path);p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    try:
        r=verify_search(a.config,a.output) if a.verify else search(a.config,a.output)
        print(json.dumps(r if a.verify else r["target_summary"],ensure_ascii=False,indent=2))
        return 2 if r.get("status")=="INCONSISTENT" else 0
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:p.exit(1,f"Target search failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
