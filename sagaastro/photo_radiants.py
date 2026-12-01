"""Compare unordered photo line endpoints to explicit same-frame apparent radiants.

No geocentric-to-apparent conversion, time direction or membership inference.
"""
from pathlib import Path
from hashlib import sha256
from math import isfinite
from .photo_evaluation import read_bounded
from .photo import verify_photo
from .verify import strict_json
from .photo_input import explicit_utc
from .events import write_json

ENU="APPARENT_DIRECTION_COMMON_LOCAL_ENU"
ICRS="APPARENT_DIRECTION_IN_PHOTO_ICRS_AXES"

def equatorial_ray(ra,dec):
    from math import radians,cos,sin
    if not all(type(v) in (int,float) and isfinite(v) for v in (ra,dec)) or not 0<=ra<360 or not -90<=dec<=90:
        raise ValueError("invalid equatorial angles")
    a,d=radians(ra),radians(dec)
    return [cos(d)*cos(a),cos(d)*sin(a),sin(d)]

def compare_endpoints(a,b,radiant,*,gate_deg=2.):
    import numpy as np
    if not isfinite(gate_deg) or not 0<gate_deg<=10:raise ValueError("invalid cross-track gate")
    def ray(v):
        v=np.asarray(v,float)
        if v.shape!=(3,) or not np.isfinite(v).all() or np.linalg.norm(v)<1e-12:raise ValueError("invalid direction")
        return v/np.linalg.norm(v)
    a,b,r=map(ray,(a,b,radiant))
    def angle(x,y):return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(x,y)),np.dot(x,y))))
    span=angle(a,b)
    if not .05<=span<=120:
        return dict(status="SPAN_UNRESOLVED",span_deg=span,membership="NOT_ESTABLISHED")
    n=np.cross(a,b);n/=np.linalg.norm(n)
    distance=float(np.degrees(np.arcsin(np.clip(abs(np.dot(r,n)),0,1))))
    return dict(status="GREAT_CIRCLE_COMPATIBLE" if distance<=gate_deg else "GREAT_CIRCLE_GATE_FAIL",
        cross_track_deg=distance,span_deg=span,endpoint_distances_deg=sorted([angle(a,r),angle(b,r)]),
        gate_deg=gate_deg,temporal_order="NOT_ESTABLISHED",antipodal_ambiguity=True,
        score_is_probability=False,membership="NOT_ESTABLISHED")

def evaluate_radiants(source,report_dir,radiants_path,*,gate_deg=2.):
    from .optics import horizontal_to_enu
    from .distortion import DistortedCamera
    from .alignment import project_fitted_direction
    import numpy as np
    if not isfinite(gate_deg) or not 0<gate_deg<=10:raise ValueError("invalid cross-track gate")
    root=Path(report_dir)
    if verify_photo(root,source)["status"]!="CONSISTENT":raise ValueError("photo consistency check failed")
    data=read_bounded(root/"photo-report.json",32*1024*1024);report=strict_json(data)
    raw=read_bounded(radiants_path,1024*1024);obj=strict_json(raw)
    keys={"format_version","photo_report_sha256","source_sha256","utc","frame","radiants"}
    if not isinstance(obj,dict) or set(obj)!=keys or type(obj["format_version"]) is not int or obj["format_version"]!=1:
        raise ValueError("invalid apparent radiant envelope")
    if obj["photo_report_sha256"]!=sha256(data).hexdigest() or obj["source_sha256"]!=report["source"]["sha256"]:
        raise ValueError("radiants must bind exact source and report hashes")
    if report["utc"] is None or explicit_utc(obj["utc"])!=report["utc"]:
        raise ValueError("explicit matching observation UTC required")
    frame=obj["frame"]
    if frame not in (ENU,ICRS):raise ValueError("same-frame apparent radiants required; geocentric radiants unsupported")
    if not isinstance(obj["radiants"],list) or not 1<=len(obj["radiants"])<=100:raise ValueError("1–100 apparent radiants required")
    candidates=[];ids=set()
    for row in obj["radiants"]:
        angles=("azimuth_deg","altitude_deg") if frame==ENU else ("ra_deg","dec_deg")
        if not isinstance(row,dict) or set(row)!={"id","name",*angles}:
            raise ValueError("invalid apparent radiant row")
        if any(not isinstance(row[k],str) or not row[k].strip() or len(row[k])>128 for k in ("id","name")) or row["id"] in ids:
            raise ValueError("invalid or duplicate radiant ID")
        u,v=(row[k] for k in angles)
        if not all(type(x) in (int,float) and isfinite(x) for x in (u,v)) or not 0<=u<360 or not -90<=v<=90:
            raise ValueError("invalid apparent radiant angles")
        direction=horizontal_to_enu(u,v) if frame==ENU else equatorial_ray(u,v)
        ids.add(row["id"]);candidates.append((row,direction))
    lines=report["linear_features"]["candidates"]
    if len(lines)>1000:raise ValueError("too many photo lines")
    if frame==ENU:
        astro=report.get("astronomy")
        if not astro or astro.get("diagnostic")!="WITHHELD_RESIDUAL_GATE_PASS" or not astro.get("solution"):
            raise ValueError("same-photo fitted model with withheld gate required")
        context=astro["context"]
        if context["image_sha256"]!=obj["source_sha256"] or context["utc"]!=report["utc"] or context["pixel_frame"]!=report["source"]["pixel_frame"]:
            raise ValueError("fitted context mismatch")
        camera=DistortedCamera(**astro["camera"]);rotation=astro["solution"]["rotation_camera_to_enu"]
        w,h=report["source"]["width"],report["source"]["height"]
        if report.get("analysis_geometry",{}).get("method")!="IDENTITY":raise ValueError("native fitted raster required")
        def endpoint(p):
            if not 0<=p[0]<w or not 0<=p[1]<h:return None
            q=project_fitted_direction(camera,rotation,*p)
            return None if q is None else horizontal_to_enu(q["azimuth_deg"],q["altitude_deg"])
        pairs=[[endpoint(p) for p in line["source_axis_endpoints_xy"]] for line in lines]
        geometry="FITTED_MODEL_NOT_CALIBRATED"
    else:
        wcs=report.get("wcs_coordinates")
        if not wcs or wcs["status"]!="HEADER_CELESTIAL_UNVERIFIED":raise ValueError("same-photo celestial WCS required")
        rows=wcs["linear_features"]
        if len(rows)!=len(lines) or any(row["source_index"]!=i for i,row in enumerate(rows)):
            raise ValueError("WCS line mapping mismatch")
        def endpoint(q):
            if q is None:return None
            if q["frame"]!="ICRS" or q["status"]!="HEADER_DERIVED_UNVERIFIED":raise ValueError("WCS frame mismatch")
            return equatorial_ray(q["ra_deg"],q["dec_deg"])
        pairs=[[endpoint(q) for q in row["endpoints"]] for row in rows]
        geometry="HEADER_DERIVED_UNVERIFIED"
    output=[]
    for i,pair in enumerate(pairs):
        if len(pair)!=2 or any(q is None for q in pair):
            output.append(dict(line_index=i,status="ENDPOINT_GEOMETRY_UNRESOLVED",comparisons=[]));continue
        comparisons=[dict(id=row["id"],name=row["name"],**compare_endpoints(*pair,ray,gate_deg=gate_deg)) for row,ray in candidates]
        output.append(dict(line_index=i,status="UNORDERED_ENDPOINT_GEOMETRY",comparisons=comparisons,
            compatible_ids=[r["id"] for r in comparisons if r["status"]=="GREAT_CIRCLE_COMPATIBLE"]))
    return dict(format_version=1,source_sha256=obj["source_sha256"],photo_report_sha256=obj["photo_report_sha256"],
        radiants_sha256=sha256(raw).hexdigest(),utc=report["utc"],frame=frame,geometry=geometry,
        radiant_provenance="CALLER_SUPPLIED_UNVERIFIED",line_model="TWO_ENDPOINT_GREAT_CIRCLE_ONLY",
        lines=output,gate_deg=gate_deg,temporal_order="NOT_ESTABLISHED",membership="NOT_ESTABLISHED",
        speed=None,scientific_validity="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","report_dir","radiants","output"):p.add_argument(name,type=Path)
    p.add_argument("--gate-deg",type=float,default=2.)
    a=p.parse_args()
    try:
        r=evaluate_radiants(a.source,a.report_dir,a.radiants,gate_deg=a.gate_deg)
        write_json(a.output,r)
        print(json.dumps(dict(lines=len(r["lines"]),membership=r["membership"])))
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:p.exit(1,f"Photo radiant comparison failed: {e}\n")
if __name__=="__main__":main()
