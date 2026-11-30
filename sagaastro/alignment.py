"""Manual known-direction attitude fit; not blind plate solving."""
from dataclasses import dataclass
from math import isfinite
from .optics import IdealCamera,horizontal_to_enu,enu_to_horizontal

@dataclass(frozen=True)
class Correspondence:
    x:float
    y:float
    azimuth_deg:float
    altitude_deg:float

def _prepare(camera,points):
    import numpy as np
    rays=[]; directions=[]; pixels=set()
    for point in points:
        if not isinstance(point,Correspondence):
            raise ValueError("expected Correspondence")
        pixel=(point.x,point.y)
        if pixel in pixels: raise ValueError("duplicate correspondence pixel")
        pixels.add(pixel)
        ray=camera.pixel_to_ray(*pixel)
        if ray is None: raise ValueError("correspondence outside projection domain")
        rays.append(ray)
        directions.append(horizontal_to_enu(point.azimuth_deg,point.altitude_deg))
    return np.asarray(rays),np.asarray(directions),pixels

def _residuals(rotation,cam,world):
    import numpy as np
    predicted=cam@rotation.T
    cross=np.linalg.norm(np.cross(predicted,world),axis=1)
    dot=np.einsum("ij,ij->i",predicted,world)
    angle=np.degrees(np.arctan2(cross,dot))
    return dict(count=len(angle),rms_deg=float(np.sqrt(np.mean(angle**2))),
                max_deg=float(np.max(angle)),individual_deg=angle.tolist())

def fit_attitude(camera,training,holdout,*,max_holdout_rms_deg=.1,max_holdout_error_deg=.25):
    """Fit only proper 3D rotation with fixed ideal intrinsics.

    Directions must be supplied in the same geometric ENU convention.
    Holdout is excluded from fit; this is not independent scientific validation.
    """
    import numpy as np
    training=list(training); holdout=list(holdout)
    if not 3<=len(training)<=1000 or not 2<=len(holdout)<=1000:
        raise ValueError("need 3–1000 fit points and 2–1000 withheld points")
    if any(not isfinite(v) or v<=0 or v>180 for v in (max_holdout_rms_deg,max_holdout_error_deg)):
        raise ValueError("invalid residual threshold")
    cam,world,pixels=_prepare(camera,training)
    hc,hw,hpixels=_prepare(camera,holdout)
    if pixels & hpixels: raise ValueError("fit and holdout pixels overlap")
    # Reject nearly parallel training directions. At least two independent
    # directions are needed; require a finite second singular value ratio.
    for rays in (cam,world,hc,hw):
        singular=np.linalg.svd(rays,compute_uv=False)
        if singular[1]/singular[0]<1e-3:
            raise ValueError("ill-conditioned correspondence directions")
    u,s,vt=np.linalg.svd(world.T@cam)
    if s[1]/s[0]<1e-6: raise ValueError("ill-conditioned covariance")
    correction=np.eye(3)
    correction[2,2]=1 if np.linalg.det(u@vt)>0 else -1
    rotation=u@correction@vt
    fit=_residuals(rotation,cam,world)
    check=_residuals(rotation,hc,hw)
    passed=check["rms_deg"]<=max_holdout_rms_deg and check["max_deg"]<=max_holdout_error_deg
    return dict(rotation_camera_to_enu=rotation.tolist(),determinant=float(np.linalg.det(rotation)),
                training=fit,holdout=check,holdout_excluded_from_fit=True,
                thresholds=dict(rms_deg=max_holdout_rms_deg,max_deg=max_holdout_error_deg),
                diagnostic="WITHHELD_RESIDUAL_GATE_PASS" if passed else "WITHHELD_RESIDUAL_GATE_FAIL",
                calibration_state="NOT_ESTABLISHED",method="FIXED_INTRINSICS_WAHBA_SVD",
                uncertainty_deg=None,independent_validation="NOT_RUN")

def project_fitted_direction(camera,rotation,x,y):
    """Diagnostic only; verify matrix is proper before applying."""
    import numpy as np
    matrix=np.asarray(rotation,dtype=float)
    if matrix.shape!=(3,3) or not np.isfinite(matrix).all() or not np.allclose(matrix.T@matrix,np.eye(3),atol=1e-8,rtol=0) or abs(np.linalg.det(matrix)-1)>1e-8:
        raise ValueError("rotation must be proper orthogonal")
    ray=camera.pixel_to_ray(x,y)
    if ray is None: return None
    result=enu_to_horizontal(matrix@np.asarray(ray))
    result["status"]="FITTED_MODEL_NOT_CALIBRATED"
    return result
