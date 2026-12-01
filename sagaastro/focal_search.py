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

def estimate_focal(image,index,*,max_hypotheses=4096):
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
    seed=[s for i,s in enumerate(usable) if i%3!=2][:12]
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
    # Competing distinct assignments with near-equal support abstain, even if
    # the second has a slightly worse residual.
    # A subset of the same assignment is not a different hypothesis.
    if any(len(other)>=len(pairs)-1 and not set(other)<=set(pairs) for other,_ in ranked[1:]):
        return result("AMBIGUOUS_FOCAL_HYPOTHESES")
    a,b=np.asarray(pairs).T;world=index.vectors[b];points=xy[a]
    i,j=np.triu_indices(len(a),1)
    target=np.arccos(np.clip(np.sum(world[i]*world[j],axis=1),-1,1))
    def residual(v):
        cam=rays(float(v[0]),points)
        return np.arccos(np.clip(np.sum(cam[i]*cam[j],axis=1),-1,1))-target
    fit=least_squares(residual,[f],bounds=([lo],[hi]),max_nfev=100)
    if not fit.success or not lo<float(fit.x[0])<hi or np.max(np.abs(residual(fit.x)))>gate:return result("FOCAL_REFINEMENT_UNRESOLVED")
    return result("FOCAL_PROPOSAL_ONLY",focal_px=float(fit.x[0])*w,seed_matches=len(pairs),
                  seed_pair_rms_deg=float(np.degrees(np.sqrt(np.mean(residual(fit.x)**2)))))

def proposal_camera(image,index):
    report=estimate_focal(image,index)
    if report["status"]!="FOCAL_PROPOSAL_ONLY":return None,report
    h,w=image.shape[:2]
    return DistortedCamera(report["focal_px"],(w-1)/2,(h-1)/2,max_theta_deg=85),report
