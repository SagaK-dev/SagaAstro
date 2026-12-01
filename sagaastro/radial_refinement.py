"""Local centered pinhole radial k1 refinement from a unique seed hypothesis.

No unknown crop, tangential distortion or independent calibration claim.
The caller must have selected seed sources before seeing withheld sources.
"""
from dataclasses import asdict
from math import atan,degrees,hypot,isfinite
from .distortion import DistortedCamera
from .optics import horizontal_to_enu
from .matching import PredictedPoint,associate

def refine_radial(camera,rotation,training,holdout,width,height):
    """Fit rotation, log focal and k1 from known tentative training identities.

    Correspondence tuples (x,y,az,alt) in analysis pixels / geometric ENU.
    Held-out points are never used in optimization.
    """
    import numpy as np
    from scipy.optimize import least_squares
    from scipy.spatial.transform import Rotation
    from .alignment import project_fitted_direction
    if camera.projection!="pinhole" or any((camera.k1,camera.k2,camera.p1,camera.p2)):raise ValueError("initial centered zero-distortion pinhole required")
    if type(width) is not int or type(height) is not int or min(width,height)<16:raise ValueError("invalid raster")
    if abs(camera.cx-(width-1)/2)>1e-6 or abs(camera.cy-(height-1)/2)>1e-6:raise ValueError("center must be fixed at raster center")
    project_fitted_direction(camera,rotation,camera.cx,camera.cy)
    r0=np.asarray(rotation,float);f0=camera.focal_px
    def data(rows,min_count):
        rows=list(rows)
        if not min_count<=len(rows)<=200:raise ValueError("insufficient or excessive correspondences")
        xy=np.asarray([(p.x,p.y) for p in rows],float)
        world=np.asarray([horizontal_to_enu(p.azimuth_deg,p.altitude_deg) for p in rows])
        if not np.isfinite(xy).all() or np.any(xy<0) or np.any(xy>=np.asarray([width,height])):raise ValueError("correspondence outside raster")
        pk={tuple(p) for p in xy};wk={tuple(p) for p in world}
        if len(pk)!=len(rows) or len(wk)!=len(rows):raise ValueError("duplicate correspondence")
        return xy,world,pk,wk
    xy,world,pk,wk=data(training,6);hx,hw,hpk,hwk=data(holdout,3)
    if pk&hpk or wk&hwk:raise ValueError("training and withheld overlap")
    centered=xy-np.asarray([camera.cx,camera.cy])
    sv=np.linalg.svd(centered-centered.mean(axis=0),compute_uv=False)
    radius=np.linalg.norm(centered,axis=1)
    corner=hypot(camera.cx,camera.cy)
    if sv[-1]<.08*min(width,height) or np.ptp(radius)<.20*corner or radius.max()<.55*corner:
        raise ValueError("insufficient spatial or radial training coverage")
    # Bound the inverse domain conservatively, including raster corners
    # at the smallest permitted focal length. DistortedCamera validates
    # global contraction; final corner inverse must also exist.
    domain=corner/f0*1.65
    theta=degrees(atan(domain))
    if not 0<theta<85:raise ValueError("radial refinement outside bounded pinhole domain")
    kbound=min(.20,.80/(3*domain*domain))
    limits=np.array([.08,.08,.08,.16,kbound])
    def model(v):
        return float(f0*np.exp(v[3])),float(v[4]),r0@Rotation.from_rotvec(v[:3]).as_matrix()
    def project(v,directions):
        f,k,r=model(v);ray=directions@r
        z=np.maximum(ray[:,2],1e-6);uv=ray[:,:2]/z[:,None]
        rr=np.sum(uv**2,axis=1)
        q=uv*(1+k*rr[:,None])*f+np.asarray([camera.cx,camera.cy])
        return q,ray[:,2],np.sqrt(rr)
    def residual(v):
        p,z,rad=project(v,world)
        return np.r_[((p-xy)/f0).ravel(),10*np.maximum(0,1e-4-z),10*np.maximum(0,rad-domain)]
    fit=least_squares(residual,np.zeros(5),bounds=(-limits,limits),loss="soft_l1",f_scale=.6/f0,x_scale="jac",max_nfev=250)
    singular=np.linalg.svd(fit.jac,compute_uv=False)
    condition=float(singular[0]/singular[-1]) if singular[-1]>0 else float("inf")
    if not fit.success or not isfinite(condition) or condition>1e5 or np.any(np.abs(fit.x)>=limits*.995):
        raise ValueError("radial fit unconverged, ill-conditioned or at bound")
    f,k,r=model(fit.x)
    refined=DistortedCamera(f,camera.cx,camera.cy,max_theta_deg=theta,k1=k)
    for x,y in ((0,0),(width-1,0),(0,height-1),(width-1,height-1)):
        if refined.pixel_to_ray(x,y) is None:raise ValueError("radial inverse does not cover raster corners")
    def errors(cam,rot,directions,observed):
        points=[cam.ray_to_pixel(ray) for ray in directions@rot]
        if any(p is None for p in points):raise ValueError("correspondence outside final domain")
        e=np.linalg.norm(np.asarray(points)-observed,axis=1)
        return dict(count=len(e),rms_px=float(np.sqrt(np.mean(e**2))),max_px=float(e.max()))
    # Compare to an optimized zero-distortion model, not a stale seed pose.
    def zero_residual(v):return residual(np.r_[v,0.])
    zero=least_squares(zero_residual,np.zeros(4),bounds=(-limits[:4],limits[:4]),loss="soft_l1",f_scale=.6/f0,x_scale="jac",max_nfev=250)
    if not zero.success:raise ValueError("zero-distortion comparison did not converge")
    zf,_,zr=model(np.r_[zero.x,0.]);zc=DistortedCamera(zf,camera.cx,camera.cy,max_theta_deg=theta)
    baseline=errors(zc,zr,world,xy);train=errors(refined,r,world,xy);held=errors(refined,r,hw,hx)
    passed=(train["rms_px"]<=.8 and train["max_px"]<=2 and held["rms_px"]<=1 and held["max_px"]<=2
        and baseline["rms_px"]-train["rms_px"]>=.20 and train["rms_px"]<=.75*baseline["rms_px"])
    return dict(camera=asdict(refined),rotation_camera_to_enu=r.tolist(),training=train,holdout=held,baseline_training=baseline,
        jacobian_condition=condition,diagnostic="WITHHELD_RESIDUAL_GATE_PASS" if passed else "RADIAL_REFINEMENT_UNRESOLVED",
        holdout_excluded_from_fit=True,method="LOCAL_ROTATION_FOCAL_K1_FIXED_CENTER",
        calibration_state="NOT_ESTABLISHED",independent_validation="NOT_RUN")

def recover_radial(camera,fit,references,width,height,*,gate_px=2.):
    """Try only a unique seed from the existing solver. No retry on ambiguity."""
    from types import SimpleNamespace
    from .alignment import Correspondence
    import numpy as np
    seed=fit.get("seed")
    if not seed or seed.get("status")!="HYPOTHESIS_ONLY":return None,dict(status="NO_UNIQUE_SEED")
    ids=fit["seed_source_indices"];held_ids=set(fit["withheld_source_indices"])
    sources=[SimpleNamespace(**s) for s in fit["point_sources"]];refs={r["id"]:r for r in references}
    pairs=[dict(source_index=ids[m["source_index"]],catalog_id=m["catalog_id"]) for m in seed["best"]["associations"]]
    if len(pairs)<6:return None,dict(status="INSUFFICIENT_RADIAL_SEED")
    def corr(m):
        s=sources[m["source_index"]];r=refs[m["catalog_id"]]
        return Correspondence(s.x,s.y,r["azimuth_deg"],r["altitude_deg"])
    def matched(cam,rot,gate):
        predicted=[]
        for r in refs.values():
            p=cam.ray_to_pixel(rot.T@np.asarray(horizontal_to_enu(r["azimuth_deg"],r["altitude_deg"])))
            if p is not None and 0<=p[0]<width and 0<=p[1]<height:predicted.append(PredictedPoint(r["id"],*p,r["azimuth_deg"],r["altitude_deg"]))
        return associate(sources,predicted,gate)["matches"]
    # Existing seed-only refit (if available) is a better starting pose.
    rotation=np.asarray(fit["solution"]["rotation_camera_to_enu"] if fit.get("solution") else seed["best"]["rotation_camera_to_enu"])
    used={m["catalog_id"] for m in pairs}
    # Associate held-out identities using only the seed pose. A wider
    # provisional gate may yield no unique matches in dense fields.
    provisional=matched(camera,rotation,4.)
    # Expand training only with mutually unique seed-source matches; never
    # add an identity that contradicts an original angular seed assignment.
    source_ids={m["source_index"] for m in pairs}
    for m in provisional:
        if m["source_index"] in ids and m["source_index"] not in source_ids and m["catalog_id"] not in used:
            pairs.append(m);source_ids.add(m["source_index"]);used.add(m["catalog_id"])
    withheld=[m for m in provisional if m["source_index"] in held_ids and m["catalog_id"] not in used]
    if len(withheld)<3:return None,dict(status="INSUFFICIENT_RADIAL_WITHHELD")
    try:solution=refine_radial(camera,rotation,list(map(corr,pairs)),list(map(corr,withheld)),width,height)
    except ValueError as e:return None,dict(status="RADIAL_FIT_REJECTED",reason=str(e))
    if solution["diagnostic"]!="WITHHELD_RESIDUAL_GATE_PASS":return None,dict(status=solution["diagnostic"],solution=solution)
    refined=DistortedCamera(**solution["camera"]);rot=np.asarray(solution["rotation_camera_to_enu"])
    final={(m["source_index"],m["catalog_id"]) for m in matched(refined,rot,gate_px)}
    preserved=fit["training_matches"]+fit["withheld_matches"] if fit["diagnostic"]=="WITHHELD_RESIDUAL_GATE_PASS" else []
    if any((m["source_index"],m["catalog_id"]) not in final for m in pairs+withheld+preserved):return None,dict(status="RADIAL_FINAL_ASSOCIATION_CONFLICT",solution=solution)
    updated=dict(fit,solution=solution,diagnostic="WITHHELD_RESIDUAL_GATE_PASS",training_matches=pairs,withheld_matches=withheld,
        method="ORIENTATION_FREE_LOCAL_RADIAL_RECOVERY_V1")
    return (refined,updated),dict(status="WITHHELD_RESIDUAL_GATE_PASS",solution=solution)
