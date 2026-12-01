"""Bounded continuous focal proposals for a centered undistorted pinhole.

For two centered image vectors u,v, x=f^2:
 cos(theta)=(x+u.v)/sqrt((x+|u|^2)(x+|v|^2)).
Solve the squared quadratic, then check the unsquared angular constraints.
Only seed sources are used to propose and refine focal length.
"""
from itertools import combinations,permutations
from math import tan,radians
from .stars import extract_sources
from .distortion import DistortedCamera

def estimate_focal(image,index,*,max_hypotheses=4096,include_competitors=False):
    import numpy as np
    from scipy.optimize import least_squares
    from scipy.spatial import cKDTree
    if type(max_hypotheses) is not int or not 1<=max_hypotheses<=4096:raise ValueError("invalid focal search budget")
    ex=extract_sources(image);sources=ex["sources"]
    tested=0
    def result(status,**extra):
        return dict(status=status,hypotheses_tested=tested,method="PINHOLE_PAIR_QUADRATIC_V1",
            focal_bounds_fov_deg=[8,140],independent_validation="NOT_RUN",**extra)
    if ex["status"]!="POINT_SOURCE_CANDIDATES" or ex["truncated"]:return result("EXTRACTION_UNRESOLVED")
    usable=[s for s in sources if not s.saturated]
    if len(usable)<8:return result("INSUFFICIENT_SOLVER_SOURCES")
    # Same pre-split as known-intrinsics solver. Never use withheld sources
    # for scoring or scale optimization.
    seed_ids=[i for rank,i in enumerate([i for i,s in enumerate(sources) if not s.saturated]) if rank%3!=2][:12]
    seed=[sources[i] for i in seed_ids]
    h,w=image.shape[:2];cx,cy=(w-1)/2,(h-1)/2
    xy=np.asarray([(s.x-cx,s.y-cy) for s in seed])/w
    lo,hi=1/(2*tan(radians(140)/2)),1/(2*tan(radians(8)/2))
    if not index.signatures:return result("NO_FOCAL_CONSENSUS")
    wi=np.asarray([i for _,i in index.signatures],dtype=int)
    ang=np.radians(np.asarray([a for a,_ in index.signatures]))
    # Catalog side order: angle opposite world index 0/1/2.
    cos2=np.cos(ang[:,2])**2
    qa=1-cos2;tree=cKDTree(index.vectors)
    # Separate proposal side tolerance from consensus angular gate.
    gate=np.radians(.12);radius=2*np.sin(np.radians(.18)/2)
    candidates={}
    def rays(f,points):
        v=np.column_stack((points,np.full(len(points),f)))
        return v/np.linalg.norm(v,axis=1)[:,None]
    def score(f,ci,world_ids):
        nonlocal tested
        tested+=1
        cam=rays(f,xy);world=index.vectors
        u,_,vt=np.linalg.svd(world[world_ids].T@cam[ci])
        d=np.eye(3);d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
        rotation=u@d@vt
        predicted=cam@rotation.T
        neighbors=tree.query_ball_point(predicted,radius)
        counts={}
        for ns in neighbors:
            for j in ns:counts[j]=counts.get(j,0)+1
        pairs=tuple((i,ns[0]) for i,ns in enumerate(neighbors) if len(ns)==1 and counts[ns[0]]==1)
        if len(pairs)<4:return
        a,b=np.asarray(pairs).T
        error=float(np.mean(np.sum((predicted[a]-world[b])**2,axis=1)))
        prev=candidates.get(pairs)
        if prev is None or error<prev[0]:candidates[pairs]=(error,f)
    # Only seven seed sources are used for triangle proposals (35 triangles).
    # All twelve seed sources score the hypotheses. Bound is fail-closed.
    for tri in combinations(range(min(7,len(seed))),3):
        for ci0,ci1,ci2 in permutations(tri):
            u,v,z=xy[[ci0,ci1,ci2]]
            A=float(u@v);B=float(u@u);C=float(v@v)
            qb=2*A-cos2*(B+C);qc=A*A-cos2*B*C
            disc=qb*qb-4*qa*qc
            valid=disc>=0
            if not valid.any():continue
            root=np.sqrt(np.maximum(disc,0))
            for x in ((-qb+root)/(2*qa),(-qb-root)/(2*qa)):
                good=np.flatnonzero(valid&(x>=lo*lo)&(x<=hi*hi))
                if not len(good):continue
                f2=x[good]
                def angle(a,b):
                    dot=f2+float(a@b)
                    den=np.sqrt((f2+float(a@a))*(f2+float(b@b)))
                    return np.arccos(np.clip(dot/den,-1,1))
                keep=(np.abs(angle(u,v)-ang[good,2])<=gate)&(np.abs(angle(u,z)-ang[good,1])<=gate)&(np.abs(angle(v,z)-ang[good,0])<=gate)
                for j in good[keep]:
                    if tested>=max_hypotheses:return result("FOCAL_SEARCH_LIMIT")
                    score(float(np.sqrt(x[j])),[ci0,ci1,ci2],wi[j])
    if not candidates:return result("NO_FOCAL_CONSENSUS")
    ranked=sorted(candidates.items(),key=lambda kv:(-len(kv[0]),kv[1][0],kv[0]))
    pairs,(_,f)=ranked[0]
    # Keep near-support distinct assignments; subsets do not add a rival.
    def pack(pairs,focal,*,kind,rms=None):
        a,b=np.asarray(pairs).T;world=index.vectors[b];points=xy[a]
        cam=rays(focal,points)
        u,_,vt=np.linalg.svd(world.T@cam)
        d=np.eye(3);d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
        rot=u@d@vt
        return dict(focal_px=focal*w,seed_matches=len(pairs),seed_pair_rms_deg=rms,
            proposal_kind=kind,seed_source_indices=seed_ids,
            seed=dict(status="HYPOTHESIS_ONLY",best=dict(rotation_camera_to_enu=rot.tolist(),
                associations=[dict(source_index=int(a),catalog_id=index.ids[b]) for a,b in pairs])))
    def refine(pairs,f):
        a,b=np.asarray(pairs).T;world=index.vectors[b];points=xy[a]
        i,j=np.triu_indices(len(a),1)
        target=np.arccos(np.clip(np.sum(world[i]*world[j],axis=1),-1,1))
        def residual(v):
            cam=rays(float(v[0]),points)
            return np.arccos(np.clip(np.sum(cam[i]*cam[j],axis=1),-1,1))-target
        fit=least_squares(residual,[f],bounds=([lo],[hi]),max_nfev=100)
        if not fit.success or not lo<float(fit.x[0])<hi:return None
        errors=residual(fit.x)
        if not np.isfinite(errors).all():return None
        proposal=pack(pairs,float(fit.x[0]),kind="REFINED_PINHOLE",
            rms=float(np.degrees(np.sqrt(np.mean(errors**2)))))
        proposal["seed_pair_max_deg"]=float(np.degrees(np.max(np.abs(errors))))
        proposal["seed_pair_gate_passed"]=bool(np.max(np.abs(errors))<=gate)
        return proposal
    rivals=[]
    for assignment,(_,scale) in ranked:
        if len(assignment)<len(pairs)-1:break
        if not any(set(assignment)<=set(previous) for previous,_ in rivals):
            rivals.append((assignment,scale))
    if len(rivals)>1:
        if not include_competitors:return result("AMBIGUOUS_FOCAL_HYPOTHESES")
        # Never silently truncate a competing set or discard an unrefined rival.
        if len(rivals)>4:return result("COMPETING_FOCAL_LIMIT",competitor_count=len(rivals))
        proposals=[refine(assignment,scale) for assignment,scale in rivals]
        if any(p is None for p in proposals):
            return result("COMPETING_FOCAL_REFINEMENT_UNRESOLVED",competitor_count=len(rivals))
        return result("COMPETING_FOCAL_PROPOSALS",competitor_count=len(rivals),proposals=proposals)
    proposal=refine(pairs,f)
    if proposal is None or not proposal["seed_pair_gate_passed"]:
        # A unique, sufficiently supported coarse pinhole assignment can
        # initialize a local radial fit. Never publish the coarse model.
        if include_competitors and len(pairs)>=6 and lo<f<hi:
            return result("RADIAL_FOCAL_PROPOSAL_ONLY",
                proposal=pack(pairs,f,kind="COARSE_RADIAL_INITIALIZER"))
        return result("FOCAL_REFINEMENT_UNRESOLVED")
    return result("FOCAL_PROPOSAL_ONLY",**{k:v for k,v in proposal.items() if k not in ("seed","seed_source_indices","proposal_kind")})

def proposal_camera(image,index,*,include_competitors=False):
    report=estimate_focal(image,index,include_competitors=include_competitors)
    if report["status"]!="FOCAL_PROPOSAL_ONLY":return None,report
    h,w=image.shape[:2]
    return DistortedCamera(report["focal_px"],(w-1)/2,(h-1)/2,max_theta_deg=85),report

def resolve_competing_focal(image,index,references,report,*,seed_catalog_limit):
    """Evaluate all retained seed-only pinhole proposals on a fixed split.

    Held-out pixels select among models; they are NOT an independent test set.
    No radial search is implied, nor exhaustiveness over the full catalog.
    """
    from .photo_attitude import solve_photo_attitude
    if report.get("status")!="COMPETING_FOCAL_PROPOSALS":
        raise ValueError("competing proposals required")
    proposals=report["proposals"]
    if not 2<=len(proposals)<=4 or len(proposals)!=report["competitor_count"]:
        raise ValueError("invalid competing proposal count")
    h,w=image.shape[:2];passed=[];trials=[]
    unresolved=False
    # Only ordinary geometric gate failures count as a tested rejection.
    rejection={"SEED_PIXEL_ASSOCIATION_CONFLICT","INSUFFICIENT_WITHHELD_MATCHES",
        "WITHHELD_RESIDUAL_GATE_FAIL","REFIT_ASSOCIATION_CONFLICT"}
    for p in proposals:
        camera=DistortedCamera(p["focal_px"],(w-1)/2,(h-1)/2,max_theta_deg=85)
        fit=solve_photo_attitude(image,camera,references,gate_px=2.,shared_index=index,
            seed_catalog_limit=seed_catalog_limit,_focal_proposal=p)
        status=fit["diagnostic"]
        pair_gate=p["seed_pair_gate_passed"]
        trials.append(dict(focal_px=camera.focal_px,basis="COMPETING_PINHOLE_FOCAL_PROPOSAL",
            status=status,seed_catalog_count=seed_catalog_limit,
            seed_pair_gate_passed=pair_gate,seed_pair_max_deg=p.get("seed_pair_max_deg"),
            training_matches=len(fit["training_matches"]),withheld_matches=len(fit["withheld_matches"]),
            seed=fit["seed"]))
        # A converged but pair-inconsistent rival can still be evaluated;
        # its pixel-gate pass cannot publish a result or silently disappear.
        if status=="WITHHELD_RESIDUAL_GATE_PASS":
            if pair_gate:passed.append((camera,"COMPETING_PINHOLE_FOCAL_PROPOSAL",fit))
            else:unresolved=True
        elif status not in rejection:unresolved=True
    diagnostic=dict(report,selection_trials=len(trials),passing_proposals=len(passed),
        holdout_used_for_model_selection=True,independent_validation="NOT_RUN")
    if unresolved:
        diagnostic["status"]="COMPETING_FOCAL_EVALUATION_UNRESOLVED"
    elif len(passed)>1:
        diagnostic["status"]="AMBIGUOUS_FOCAL_HYPOTHESES"
    elif len(passed)==1 and len(passed[0][2]["withheld_matches"])>=3:
        diagnostic["status"]="COMPETING_FOCAL_SELECTED"
        return passed[0],diagnostic,trials
    else:
        diagnostic["status"]="COMPETING_FOCAL_NO_UNIQUE_PASS"
    return None,diagnostic,trials

def resolve_radial_focal(image,index,references,report,*,seed_catalog_limit):
    """Recover a unique seed after the undistorted focal fit fails.

    The initializer is never an accepted calibration. The existing radial
    fitter must meet its training/withheld and association preservation gates.
    """
    from .photo_attitude import solve_photo_attitude
    from .radial_refinement import recover_radial
    if report.get("status")!="RADIAL_FOCAL_PROPOSAL_ONLY":
        raise ValueError("radial focal initializer required")
    proposal=report["proposal"];h,w=image.shape[:2]
    camera=DistortedCamera(proposal["focal_px"],(w-1)/2,(h-1)/2,max_theta_deg=85)
    fit=solve_photo_attitude(image,camera,references,gate_px=2.,shared_index=index,
        seed_catalog_limit=seed_catalog_limit,_focal_proposal=proposal)
    trial=dict(focal_px=camera.focal_px,basis="COARSE_RADIAL_FOCAL_INITIALIZER",
        status=fit["diagnostic"],seed_catalog_count=seed_catalog_limit,
        training_matches=len(fit["training_matches"]),withheld_matches=len(fit["withheld_matches"]),seed=fit["seed"])
    diagnostic=dict(report,independent_validation="NOT_RUN")
    if not fit.get("seed") or fit["seed"]["status"]!="HYPOTHESIS_ONLY":
        diagnostic["status"]="RADIAL_FOCAL_INITIALIZER_REJECTED"
        return None,diagnostic,[trial]
    recovered,radial=recover_radial(camera,fit,references,w,h)
    trial["radial_recovery"]=radial
    if recovered is None:
        diagnostic["status"]="RADIAL_FOCAL_RECOVERY_UNRESOLVED"
        return None,diagnostic,[trial]
    refined,updated=recovered
    diagnostic["status"]="RADIAL_FOCAL_RECOVERY_SELECTED"
    return (refined,"LOCAL_RADIAL_FOCAL_RECOVERY",updated),diagnostic,[trial]
