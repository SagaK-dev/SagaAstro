"""Bounded cross-photo scale proposals, never borrowed identities or poses.

Only independently solved first-pass photos may donate a centered pinhole
scale. Other photographs can have different lenses, crops or zoom settings.
Every retry must solve its own catalog correspondences and pass its own gates.
"""
from math import atan,degrees,isfinite
from .discovery import discover_photo

MAX_DONOR_SCALES=3
# Do not override ambiguous assignments, resource limits, or caller FOV.
RETRYABLE={"NO_FOCAL_CONSENSUS","FOCAL_REFINEMENT_UNRESOLVED",
           "RADIAL_FOCAL_RECOVERY_UNRESOLVED"}
GEOMETRIC_REJECTIONS={"NO_CONSENSUS","SEED_PIXEL_ASSOCIATION_CONFLICT",
                      "INSUFFICIENT_WITHHELD_MATCHES","WITHHELD_RESIDUAL_GATE_FAIL",
                      "REFIT_ASSOCIATION_CONFLICT"}

def _supported(report):
    if report.get("status")!="CANDIDATE_LIST_AVAILABLE":return False
    fit=report.get("alignment",{})
    return (fit.get("diagnostic")=="WITHHELD_RESIDUAL_GATE_PASS"
            and fit.get("training",{}).get("count",0)>=6
            and fit.get("holdout",{}).get("count",0)>=3)

def _donor(report):
    if not _supported(report):return None
    cam=report["model"]["camera"];h,w=report["image_shape"][:2]
    if cam.get("projection")!="pinhole" or any(cam.get(k,0) for k in ("k1","k2","p1","p2")):
        return None
    focal=cam["focal_px"]
    if not isfinite(focal) or focal<=0 or w<=0 or h<=0:return None
    if abs(cam["cx"]-(w-1)/2)>1e-6 or abs(cam["cy"]-(h-1)/2)>1e-6:return None
    fov=degrees(2*atan(w/(2*focal)))
    if not 8<=fov<=140:return None
    return h,w,fov

def _candidates(first,target):
    h,w=target["image_shape"][:2]
    candidates={}
    for i,(_,report) in enumerate(first,1):
        d=_donor(report)
        if d is None or report["source_sha256"]==target["source_sha256"]:continue
        dh,dw,fov=d
        # Only equal raster aspect ratios. Equal aspect is not proof of
        # equal camera, crop, or zoom. No pose/identity copying.
        if dh*w!=dw*h:continue
        key=round(fov,4)
        candidates.setdefault(key,[]).append(dict(photo=i,source_sha256=report["source_sha256"],fov_deg=fov))
    return sorted(candidates.items())

def _rejected(report):
    if report.get("status")!="ALIGNMENT_UNRESOLVED":return False
    trials=report.get("trials",[])
    return bool(trials) and all(t.get("status") in GEOMETRIC_REJECTIONS for t in trials)

def discover_series(photos,catalog,labels,**common):
    """photos: 1–8 (source, per-photo kwargs) pairs, in caller order.

    Results have the original discover_photo shape. First-pass results are
    frozen as donors; there is no chained recovery. At most 3 retries/photo,
    all evaluated before selecting a unique passing model.
    """
    photos=list(photos)
    if not 1<=len(photos)<=8:raise ValueError("1–8 photos required")
    # Merge options once, consistently for both passes (per-photo wins).
    photos=[(path,dict(common,**opts)) for path,opts in photos]
    first=[discover_photo(path,catalog,labels,**opts) for path,opts in photos]
    if len({r["source_sha256"] for _,r in first})!=len(first):
        raise ValueError("duplicate photo bytes")
    results=[]
    for (path,opts),(image,original) in zip(photos,first):
        if opts.get("horizontal_fov") is not None or original["status"] not in RETRYABLE:
            results.append((image,original));continue
        candidates=_candidates(first,original)
        audit=dict(method="CROSS_PHOTO_SCALE_PROPOSAL_V1",initial_status=original["status"],
            initial_focal_diagnostic=original.get("focal_diagnostic"),initial_trials=original.get("trials",[]),
            proposed_scales=len(candidates),trials=[],identity="NOT_ESTABLISHED",
            independent_validation="NOT_RUN",camera_equivalence="NOT_ESTABLISHED")
        if not candidates or len(candidates)>MAX_DONOR_SCALES:
            audit["status"]="NO_COMPATIBLE_DONOR" if not candidates else "DONOR_SCALE_LIMIT"
            results.append((image,dict(original,series_recovery=audit)));continue
        passing=[];unresolved=False
        for fov,donors in candidates:
            # Copy only scalar FOV, never the donor rotation, time or catalog matches.
            kwargs=dict(opts,horizontal_fov=fov,_allow_tight_satellite=False)
            candidate_image,report=discover_photo(path,catalog,labels,**kwargs)
            if report["source_sha256"]!=original["source_sha256"]:
                raise ValueError("photo changed between discovery passes")
            supported=_supported(report)
            audit["trials"].append(dict(fov_deg=fov,donors=donors,status=report["status"],
                supported=supported,alignment_trials=report.get("trials",[])))
            if supported:passing.append((candidate_image,report,fov))
            elif not _rejected(report):unresolved=True
        audit["passing_scales"]=len(passing)
        if len(passing)==1 and not unresolved:
            candidate_image,report,fov=passing[0]
            # Caller-FOV is only the underlying solver entry point, not its
            # provenance. Preserve radial recovery's final model if present.
            report=dict(report,model=dict(report["model"]),trials=[dict(t) for t in report["trials"]])
            if report["model"]["basis"]=="CALLER_HORIZONTAL_FOV":
                report["model"]["basis"]="CROSS_PHOTO_FOV_PROPOSAL"
            for t in report["trials"]:
                if t["basis"]=="CALLER_HORIZONTAL_FOV":t["basis"]="CROSS_PHOTO_FOV_PROPOSAL"
            audit["status"]="UNIQUE_SUPPORTED_SCALE";audit["selected_fov_deg"]=fov
            results.append((candidate_image,dict(report,series_recovery=audit)))
        else:
            audit["status"]="COMPETING_SUPPORTED_SCALES" if len(passing)>1 else "DONOR_EVALUATION_UNRESOLVED" if unresolved else "NO_SUPPORTED_DONOR_SCALE"
            results.append((image,dict(original,series_recovery=audit)))
    return results
