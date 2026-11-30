"""Local, prior-guided image/catalog diagnostic; not a calibrated observation."""
import argparse,json
from dataclasses import asdict
from pathlib import Path
from hashlib import sha256
from .catalog import load_catalog,predict
from .stars import extract_sources
from .matching import associate,project_catalog,robust_attitude
from .alignment import Correspondence,fit_attitude
from .distortion import DistortedCamera
from .optics import Orientation
from .observe import profile_snapshot
from .events import write_json

def digest_json(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def diagnose(image,camera,orientation,predictions,*,gate_px=5):
    sources=extract_sources(image)
    projected=project_catalog(camera,orientation,predictions,image.shape[1],image.shape[0])
    associations=associate(sources["sources"],projected,gate_px)
    report=dict(point_sources=[asdict(s) for s in sources["sources"]],
                extraction={k:v for k,v in sources.items() if k!="sources"},
                predicted_points=[asdict(p) for p in projected],association=associations,
                calibration_state="NOT_ESTABLISHED",solution=None,method="PRIOR_GUIDED")
    matches=sorted(associations["matches"],key=lambda m:m["catalog_id"])
    if len(matches)<6:
        report["diagnostic"]="INSUFFICIENT_ASSOCIATIONS"
        return report
    # Split by stable catalog ID before robust fitting. Matches themselves
    # depend on the prior, so this is not independent truth.
    hold=[m for i,m in enumerate(matches) if i%3==0]
    train=[m for i,m in enumerate(matches) if i%3!=0]
    def correspondence(m):
        s=sources["sources"][m["source_index"]];p=projected[m["prediction_index"]]
        return Correspondence(s.x,s.y,p.azimuth_deg,p.altitude_deg)
    train_pts=list(map(correspondence,train))
    hold_pts=list(map(correspondence,hold))
    try:
        robust=robust_attitude(camera,train_pts)
        inliers=[train_pts[i] for i in robust["inlier_indices"]]
        fitted=fit_attitude(camera,inliers,hold_pts)
    except ValueError as error:
        report.update(diagnostic="FIT_REJECTED",reason=str(error))
        return report
    report.update(diagnostic=fitted["diagnostic"],solution=fitted,robust_training=robust,
                  training_ids=[m["catalog_id"] for m in train],holdout_ids=[m["catalog_id"] for m in hold],
                  identification_status="NOT_ESTABLISHED")
    return report

def context_status(report,snapshot,*,camera_generation=None,source_sha256=None):
    """Check context compatibility only, never promote a diagnostic to VALID."""
    context=report["context"]
    mismatch=[]
    if context["profile_id"]!=snapshot["profile_id"]: mismatch.append("profile_id")
    if context["profile_revision"]!=snapshot["revision"]: mismatch.append("profile_revision")
    if context["config_sha256"]!=digest_json(snapshot["config"]): mismatch.append("config_sha256")
    if context["camera_generation"]!=camera_generation: mismatch.append("camera_generation")
    if context["image_sha256"]!=source_sha256: mismatch.append("image_sha256")
    return dict(status="CONTEXT_MISMATCH" if mismatch else "CONTEXT_MATCH_DIAGNOSTIC_ONLY",
                differences=mismatch,calibration_state="NOT_ESTABLISHED")

def run(image_path,output,catalog_path,manifest_path,model_path,utc,snapshot,*,gate_px=5,overlay=None,gaia=False,allow_prediction=False,max_prediction_days=90):
    import cv2,numpy as np
    def bounded(path,n):
        with Path(path).open("rb") as f: data=f.read(n+1)
        if len(data)>n: raise ValueError("input exceeds byte limit")
        return data
    # Trusted local images only; decoded-size check occurs after codec allocation.
    image_bytes=bounded(image_path,32*1024*1024)
    image=cv2.imdecode(np.frombuffer(image_bytes,dtype=np.uint8),cv2.IMREAD_COLOR)
    if image is None: raise ValueError("image decode failed")
    model_bytes=bounded(model_path,64*1024)
    data=json.loads(model_bytes)
    if set(data)!={"camera","orientation"}: raise ValueError("expected camera and orientation")
    camera=DistortedCamera(**data["camera"])
    orientation=Orientation(**data["orientation"])
    site=snapshot["config"]["site"]
    if any(site[k] is None for k in ("latitude_deg","longitude_deg","elevation_m")):
        raise ValueError("explicit site latitude, longitude and elevation required")
    if gaia:
        from .gaia import load_gaia
        catalog=load_gaia(catalog_path,manifest_path)
    else:
        catalog=load_catalog(catalog_path,manifest_path)
    predictions=predict(catalog,utc,site["latitude_deg"],site["longitude_deg"],site["elevation_m"],
                        allow_prediction=allow_prediction,max_prediction_days=max_prediction_days)
    report=diagnose(image,camera,orientation,predictions["stars"],gate_px=gate_px)
    report.update(format_version=1,camera=asdict(camera),prior_orientation=asdict(orientation),
        prediction_provenance={k:v for k,v in predictions.items() if k!="stars"},
        context=dict(profile_id=snapshot["profile_id"],profile_revision=snapshot["revision"],
                     config_sha256=digest_json(snapshot["config"]),camera_generation=None,
                     image_sha256=sha256(image_bytes).hexdigest(),model_sha256=sha256(model_bytes).hexdigest(),utc=utc,
                     time_status="CALLER_SUPPLIED_UNVERIFIED",image_shape=list(image.shape)),
        scientific_validity="NOT_ESTABLISHED")
    if overlay is not None:
        if Path(overlay).resolve()==Path(output).resolve() or Path(overlay).exists() or Path(output).exists():
            raise FileExistsError("diagnostic outputs must be separate new files")
        from .overlay import save_overlay
        save_overlay(overlay,image,report)
        report["overlay_status"]="DIAGNOSTIC_PNG_WRITTEN"
    write_json(output,report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("image","output","catalog","manifest","model","db"):
        p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--utc",required=True)
    p.add_argument("--profile",required=True)
    p.add_argument("--revision",type=int)
    p.add_argument("--overlay",type=Path,help="optional new annotated PNG (not calibrated)")
    p.add_argument("--gate-px",type=float,default=5)
    p.add_argument("--gaia-dr3",action="store_true")
    p.add_argument("--allow-iers-prediction",action="store_true")
    p.add_argument("--max-prediction-days",type=int,default=90)
    a=p.parse_args()
    try:
        r=run(a.image,a.output,a.catalog,a.manifest,a.model,a.utc,
              profile_snapshot(a.db,a.profile,a.revision),gate_px=a.gate_px,overlay=a.overlay,gaia=a.gaia_dr3,allow_prediction=a.allow_iers_prediction,max_prediction_days=a.max_prediction_days)
        print(r["diagnostic"])
        return 0 if r["diagnostic"]=="WITHHELD_RESIDUAL_GATE_PASS" else 1
    except (ValueError,TypeError,KeyError,OSError,ImportError) as e:
        p.exit(1,f"Plate diagnostic failed: {e}\n")

if __name__=="__main__": raise SystemExit(main())
