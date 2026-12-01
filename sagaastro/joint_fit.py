"""Local simultaneous attitude, focal length and principal-point fit.

Distortion/projection are held fixed. Known identities and a near initial
model are required. No real calibration or uncertainty claim.
"""
from dataclasses import asdict,replace
from math import isfinite
from .alignment import Correspondence,project_fitted_direction
from .optics import horizontal_to_enu
from .distortion import DistortedCamera

def fit_joint(initial,rotation,training,holdout,*,max_holdout_rms_px=1.,max_holdout_error_px=3.):
    import numpy as np
    from scipy.optimize import least_squares
    from scipy.spatial.transform import Rotation
    if not isinstance(initial,DistortedCamera):raise ValueError("expected DistortedCamera")
    project_fitted_direction(initial,rotation,initial.cx,initial.cy)
    r0=np.asarray(rotation,dtype=float)
    training,holdout=list(training),list(holdout)
    if not 10<=len(training)<=1000 or not 3<=len(holdout)<=1000:
        raise ValueError("need 10–1000 training and 3–1000 holdout points")
    if not all(isfinite(v) and v>0 for v in (max_holdout_rms_px,max_holdout_error_px)):
        raise ValueError("invalid residual gates")
    def data(points):
        pixels=[];directions=[]
        for p in points:
            if not isinstance(p,Correspondence) or not all(isfinite(v) for v in (p.x,p.y)):
                raise ValueError("invalid correspondence")
            pixels.append((p.x,p.y))
            directions.append(horizontal_to_enu(p.azimuth_deg,p.altitude_deg))
        keys=set(pixels);worldkeys=set(directions)
        if len(keys)!=len(points) or len(worldkeys)!=len(points):raise ValueError("duplicate correspondence")
        xy=np.asarray(pixels);world=np.asarray(directions)
        s=np.linalg.svd(xy-xy.mean(axis=0),compute_uv=False)
        if s[-1]<1 or s[-1]/s[0]<.03:raise ValueError("poor two-dimensional coverage")
        return xy,world,keys,worldkeys
    xy,w,keys,dirs=data(training);hx,hw,hkeys,hdirs=data(holdout)
    if keys&hkeys or dirs&hdirs:raise ValueError("training/holdout overlap")
    f0=initial.focal_px;theta_max=np.radians(initial.max_theta_deg)
    def model(v):
        return replace(initial,focal_px=float(f0*np.exp(v[3])),
                       cx=float(initial.cx+f0*v[4]),cy=float(initial.cy+f0*v[5])),r0@Rotation.from_rotvec(v[:3]).as_matrix()
    def project(v,world):
        camera,r=model(v)
        ray=world@r
        rho=np.hypot(ray[:,0],ray[:,1])
        theta=np.arctan2(rho,ray[:,2])
        angle=np.minimum(theta,theta_max)
        radial=np.tan(angle) if camera.projection=="pinhole" else angle
        x=radial*np.divide(ray[:,0],rho,out=np.zeros_like(rho),where=rho>1e-12)
        y=radial*np.divide(ray[:,1],rho,out=np.zeros_like(rho),where=rho>1e-12)
        u,vv=camera.distort(x,y)
        return np.column_stack((camera.cx+camera.focal_px*u,camera.cy+camera.focal_px*vv)),theta
    def residual(v):
        p,theta=project(v,w)
        # Fixed residual shape; penalize rays leaving the certified domain.
        return np.r_[((p-xy)/f0).ravel(),10*np.maximum(0,theta-theta_max)]
    bounds=np.array([.15,.15,.15,.35,.25,.25])
    fit=least_squares(residual,np.zeros(6),bounds=(-bounds,bounds),loss="soft_l1",
                      f_scale=1/f0,x_scale="jac",max_nfev=500)
    s=np.linalg.svd(fit.jac,compute_uv=False)
    condition=float(s[0]/s[-1]) if s[-1]>0 else None
    if not fit.success or condition is None or condition>1e6 or np.any(np.abs(fit.x)>=bounds*.999):
        raise ValueError("joint fit ill-conditioned, unconverged or at parameter bound")
    camera,r=model(fit.x)
    def metrics(world,obs):
        pixels=[camera.ray_to_pixel(ray) for ray in world@r]
        if any(p is None for p in pixels):raise ValueError("final correspondence outside optical domain")
        errors=np.linalg.norm(np.asarray(pixels)-obs,axis=1)
        return dict(count=len(errors),rms_px=float(np.sqrt(np.mean(errors**2))),max_px=float(errors.max()))
    tr=metrics(w,xy);ho=metrics(hw,hx)
    passed=ho["rms_px"]<=max_holdout_rms_px and ho["max_px"]<=max_holdout_error_px
    return dict(camera=asdict(camera),rotation_camera_to_enu=r.tolist(),training=tr,holdout=ho,
                jacobian_condition=condition,holdout_excluded_from_fit=True,distortion_fixed=True,
                diagnostic="WITHHELD_RESIDUAL_GATE_PASS" if passed else "WITHHELD_RESIDUAL_GATE_FAIL",
                thresholds=dict(rms_px=max_holdout_rms_px,max_px=max_holdout_error_px),
                method="LOCAL_JOINT_ROTATION_FOCAL_CENTER_FIXED_DISTORTION",
                calibration_state="NOT_ESTABLISHED",uncertainty=None,independent_validation="NOT_RUN")

def main():
    import argparse,json
    from pathlib import Path
    from hashlib import sha256
    from .verify import strict_json
    from .events import write_json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    try:
        with a.input.open("rb") as f:data=f.read(1024*1024+1)
        if len(data)>1024*1024:raise ValueError("input too large")
        obj=strict_json(data)
        if not isinstance(obj,dict) or set(obj)!={"camera","rotation","training","holdout"}:raise ValueError("invalid input envelope")
        result=fit_joint(DistortedCamera(**obj["camera"]),obj["rotation"],
                         [Correspondence(**x) for x in obj["training"]],[Correspondence(**x) for x in obj["holdout"]])
        result.update(input_sha256=sha256(data).hexdigest(),format_version=1)
        write_json(a.output,result)
    except (ValueError,TypeError,KeyError,OSError,ImportError) as e:p.exit(1,f"Joint fit failed: {e}\n")

if __name__=="__main__":main()
