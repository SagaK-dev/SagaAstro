"""Prior-guided point-source association, not blind plate solving."""
from dataclasses import dataclass
from math import hypot,isfinite
from .optics import horizontal_to_enu

@dataclass(frozen=True)
class PredictedPoint:
    id:str
    x:float
    y:float
    azimuth_deg:float
    altitude_deg:float

def project_catalog(camera,orientation,predictions,width,height):
    if type(width) is not int or type(height) is not int or min(width,height)<1:
        raise ValueError("invalid image dimensions")
    rows=[]
    for star in predictions:
        ray=orientation.enu_to_camera(horizontal_to_enu(star["azimuth_deg"],star["altitude_deg"]))
        pixel=camera.ray_to_pixel(ray)
        if pixel is not None and 0<=pixel[0]<width and 0<=pixel[1]<height:
            rows.append(PredictedPoint(star["id"],*pixel,star["azimuth_deg"],star["altitude_deg"]))
    return rows

def associate(sources,predictions,gate_px=5):
    """Mutual unique gate; ambiguous cases remain unassigned."""
    if not isfinite(gate_px) or not 0<gate_px<=1000:
        raise ValueError("invalid matching gate")
    sources,predictions=list(sources),list(predictions)
    if len(sources)>1000 or len(predictions)>10000: raise ValueError("matching input exceeds limit")
    if len({p.id for p in predictions})!=len(predictions): raise ValueError("duplicate predicted IDs")
    if any(not isfinite(v) for p in sources+predictions for v in (p.x,p.y)):
        raise ValueError("nonfinite position")
    forward=[[] for _ in sources]
    back=[[] for _ in predictions]
    for i,s in enumerate(sources):
        if s.saturated: continue
        for j,p in enumerate(predictions):
            distance=hypot(s.x-p.x,s.y-p.y)
            if distance<=gate_px:
                forward[i].append((j,distance))
                back[j].append(i)
    rows=[]
    for i,choices in enumerate(forward):
        if len(choices)==1 and len(back[choices[0][0]])==1:
            j,distance=choices[0]
            rows.append(dict(source_index=i,catalog_id=predictions[j].id,prediction_index=j,
                             residual_px=distance,status="ASSOCIATION_CANDIDATE"))
    return dict(matches=rows,unmatched_sources=len(sources)-len(rows),
                ambiguous_sources=sum(bool(c) and (len(c)>1 or len(back[c[0][0]])>1) for c in forward),
                identification_status="NOT_ESTABLISHED")

def robust_attitude(camera,correspondences,*,gate_deg=.15,max_trials=256,seed=0):
    """Deterministic bounded RANSAC using supplied tentative correspondences.

    Not an independent holdout, not a blind catalog search.
    """
    import random
    import numpy as np
    from .alignment import _prepare,_residuals
    pts=list(correspondences)
    if not 4<=len(pts)<=1000 or not isfinite(gate_deg) or not 0<gate_deg<10 or type(max_trials) is not int or not 1<=max_trials<=2048:
        raise ValueError("invalid RANSAC input")
    cam,world,_=_prepare(camera,pts)
    rng=random.Random(seed)
    def fit(indices):
        a,b=cam[indices],world[indices]
        u,s,vt=np.linalg.svd(b.T@a)
        if s[0]<=0 or s[1]/s[0]<1e-6: return None
        d=np.eye(3); d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
        return u@d@vt
    best=None; best_count=0; best_error=float("inf")
    for _ in range(max_trials):
        r=fit(rng.sample(range(len(pts)),3))
        if r is None: continue
        errors=np.asarray(_residuals(r,cam,world)["individual_deg"])
        indices=np.flatnonzero(errors<=gate_deg)
        if len(indices)<3: continue
        loss=float(np.sum(errors[indices]**2))
        if len(indices)>best_count or (len(indices)==best_count and loss<best_error):
            best,best_count,best_error=indices,len(indices),loss
    if best is None or best_count<4: raise ValueError("no sufficient consensus")
    r=fit(best)
    if r is None: raise ValueError("degenerate consensus")
    all_errors=np.asarray(_residuals(r,cam,world)["individual_deg"])
    final=np.flatnonzero(all_errors<=gate_deg)
    if len(final)<4: raise ValueError("consensus lost during refit")
    return dict(rotation_camera_to_enu=r.tolist(),inlier_indices=final.tolist(),
                outlier_indices=np.flatnonzero(all_errors>gate_deg).tolist(),
                residual_deg=all_errors.tolist(),gate_deg=gate_deg,trials=max_trials,
                seed=seed,calibration_state="NOT_ESTABLISHED",holdout_status="NOT_RUN")
