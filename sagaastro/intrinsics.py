"""Fit focal length, center and restricted distortion for known attitude."""
from dataclasses import asdict
from math import isfinite
from .distortion import DistortedCamera
from .alignment import Correspondence
from .optics import horizontal_to_enu

def fit_intrinsics(initial,rotation,training,holdout):
    """Known attitude only, bounded least squares; holdout never enters fit."""
    import numpy as np
    from scipy.optimize import least_squares
    from .alignment import project_fitted_direction
    # Reuse strict rotation check; the center is always inside the ideal domain.
    project_fitted_direction(initial,rotation,initial.cx,initial.cy)
    matrix=np.asarray(rotation,dtype=float)
    training,holdout=list(training),list(holdout)
    if not 8<=len(training)<=1000 or not 3<=len(holdout)<=1000:
        raise ValueError("need 8–1000 training and 3–1000 withheld points")
    def data(points):
        pixels=[]; rays=[]
        for p in points:
            if not isinstance(p,Correspondence) or not all(isfinite(v) for v in (p.x,p.y)):
                raise ValueError("invalid correspondence")
            pixels.append((p.x,p.y))
            rays.append(matrix.T@np.asarray(horizontal_to_enu(p.azimuth_deg,p.altitude_deg)))
        if len(set(pixels))!=len(pixels): raise ValueError("duplicate pixels")
        return np.asarray(pixels),rays,set(pixels)
    xy,rays,keys=data(training)
    hx,hr,hkeys=data(holdout)
    if keys&hkeys: raise ValueError("overlap between fit and holdout")
    if initial.projection=="pinhole":
        if any(r[2]<=0 for r in rays+hr): raise ValueError("behind camera")
    from .optics import IdealCamera
    base=IdealCamera(1,0,0,initial.projection,initial.max_theta_deg)
    def normalized(items):
        coords=[base.ray_to_pixel(r) for r in items]
        if any(v is None for v in coords): raise ValueError("ray outside model domain")
        return np.asarray(coords)
    q=normalized(rays); hq=normalized(hr)
    # Parameter bounds divide a conservative injectivity budget across terms.
    r=initial.radius_limit
    limits=np.array([min(1,.2/(3*r*r)),min(1,.2/(5*r**4))])
    if initial.projection=="pinhole":
        limits=np.r_[limits,[min(1,.2/(8*r))]*2]
    d=len(limits)
    x0=np.r_[initial.focal_px,initial.cx,initial.cy,[initial.k1,initial.k2,initial.p1,initial.p2][:d]]
    f=initial.focal_px
    lower=np.r_[f*.25,initial.cx-2*f,initial.cy-2*f,-limits]
    upper=np.r_[f*4,initial.cx+2*f,initial.cy+2*f,limits]
    if np.any(x0<lower) or np.any(x0>upper): raise ValueError("initial distortion outside fit bounds")
    def predict(v,coords):
        x,y=coords.T
        r2=x*x+y*y
        k1,k2=v[3:5]; p1,p2=v[5:7] if d==4 else (0.,0.)
        s=1+k1*r2+k2*r2*r2
        return np.column_stack((v[1]+v[0]*(x*s+2*p1*x*y+p2*(r2+2*x*x)),
                                v[2]+v[0]*(y*s+p1*(r2+2*y*y)+2*p2*x*y)))
    def residual(v): return (predict(v,q)-xy).ravel()
    result=least_squares(residual,x0,bounds=(lower,upper),loss="soft_l1",f_scale=1,
                         x_scale="jac",max_nfev=1000)
    singular=np.linalg.svd(result.jac,compute_uv=False)
    condition=float(singular[0]/singular[-1]) if singular[-1]>0 else None
    if not result.success or condition is None or condition>1e9:
        raise ValueError("intrinsic fit failed or ill-conditioned")
    v=result.x
    camera=DistortedCamera(float(v[0]),float(v[1]),float(v[2]),initial.projection,
                           initial.max_theta_deg,float(v[3]),float(v[4]),
                           float(v[5]) if d==4 else 0.,float(v[6]) if d==4 else 0.)
    def metrics(pred,obs):
        errors=np.linalg.norm(pred-obs,axis=1)
        return dict(rms_px=float(np.sqrt(np.mean(errors**2))),max_px=float(errors.max()),count=len(errors))
    return dict(camera=asdict(camera),training=metrics(predict(v,q),xy),
                holdout=metrics(predict(v,hq),hx),jacobian_condition=condition,
                holdout_excluded_from_fit=True,attitude_fixed=True,
                calibration_state="NOT_ESTABLISHED",uncertainty=None)
