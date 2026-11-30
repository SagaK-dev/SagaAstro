"""Bounded angular-triangle attitude hypotheses, not all-sky blind solving."""
from itertools import combinations
from bisect import bisect_left,bisect_right
from math import isfinite

def triangle_seed(camera,sources,catalog_directions,*,triangle_gate_deg=.08,
                  match_gate_deg=.12,max_hypotheses=512):
    """Known intrinsics, small caller-selected catalog subset.

    A hypothesis is ranked using the same inputs that generated it. No holdout.
    Exceeding the search budget never returns a successful unique solution.
    """
    import numpy as np
    from .optics import horizontal_to_enu
    if not all(isfinite(v) and 0<v<2 for v in (triangle_gate_deg,match_gate_deg)):
        raise ValueError("invalid angular gate")
    if type(max_hypotheses) is not int or not 1<=max_hypotheses<=4096:
        raise ValueError("invalid hypothesis limit")
    indexed=[(i,s) for i,s in enumerate(sources) if not s.saturated]
    source_indices=[i for i,_ in indexed]
    sources=[s for _,s in indexed]
    rows=list(catalog_directions)
    if not 4<=len(sources)<=16 or not 4<=len(rows)<=40:
        raise ValueError("requires 4–16 unsaturated sources and 4–40 catalog directions")
    if len({r["id"] for r in rows})!=len(rows): raise ValueError("duplicate catalog IDs")
    rays=[camera.pixel_to_ray(s.x,s.y) for s in sources]
    if any(r is None for r in rays): raise ValueError("source outside model")
    cam=np.asarray(rays)
    world=np.asarray([horizontal_to_enu(r["azimuth_deg"],r["altitude_deg"]) for r in rows])
    def signatures(v):
        angles=np.degrees(np.arccos(np.clip(v@v.T,-1,1)))
        result=[]
        for i,j,k in combinations(range(len(v)),3):
            # Side opposite each vertex identifies that vertex for scalene triangles.
            side=[(angles[j,k],i),(angles[i,k],j),(angles[i,j],k)]
            side.sort()
            lengths=tuple(float(s[0]) for s in side)
            if lengths[0]<4*triangle_gate_deg or min(lengths[1]-lengths[0],lengths[2]-lengths[1])<4*triangle_gate_deg:
                continue
            order=tuple(s[1] for s in side)
            if abs(np.linalg.det(v[list(order)]))<1e-5: continue
            result.append((lengths,order))
        return sorted(result)
    cs=signatures(cam); ws=signatures(world)
    first=[x[0][0] for x in ws]
    tested=0; candidates={}
    threshold=np.cos(np.radians(match_gate_deg))
    for lengths,ci in cs:
        lo=bisect_left(first,lengths[0]-triangle_gate_deg)
        hi=bisect_right(first,lengths[0]+triangle_gate_deg)
        for other,wi in ws[lo:hi]:
            if max(abs(a-b) for a,b in zip(lengths,other))>triangle_gate_deg: continue
            if tested>=max_hypotheses:
                return dict(status="SEARCH_LIMIT",hypotheses_tested=tested,
                            best=None,calibration_state="NOT_ESTABLISHED")
            tested+=1
            u,s,vt=np.linalg.svd(world[list(wi)].T@cam[list(ci)])
            d=np.eye(3);d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
            r=u@d@vt
            dots=(cam@r.T)@world.T
            good=dots>=threshold
            pairs=[(i,int(np.flatnonzero(good[i])[0])) for i in range(len(cam))
                   if good[i].sum()==1 and good[:,int(np.flatnonzero(good[i])[0])].sum()==1]
            if len(pairs)<4: continue
            rms=float(np.sqrt(np.mean([np.degrees(np.arccos(np.clip(dots[i,j],-1,1)))**2 for i,j in pairs])))
            key=(len(pairs),-rms)
            candidate=(key,r,pairs,rms)
            identity=tuple(pairs)
            prior=candidates.get(identity)
            if prior is None or key>prior[0]:
                candidates[identity]=candidate
    ranked=sorted(candidates.values(),key=lambda v:v[0],reverse=True)
    best=ranked[0] if ranked else None
    runner=ranked[1] if len(ranked)>1 else None
    if best is None:
        return dict(status="NO_CONSENSUS",hypotheses_tested=tested,best=None,
                    calibration_state="NOT_ESTABLISHED")
    if runner is not None and runner[0][0]>=best[0][0]-1:
        return dict(status="AMBIGUOUS_HYPOTHESES",hypotheses_tested=tested,best=None,
                    calibration_state="NOT_ESTABLISHED")
    return dict(status="HYPOTHESIS_ONLY",hypotheses_tested=tested,
                best=dict(rotation_camera_to_enu=best[1].tolist(),rms_deg=best[3],
                          associations=[dict(source_index=source_indices[i],catalog_id=rows[j]["id"]) for i,j in best[2]]),
                calibration_state="NOT_ESTABLISHED",holdout_status="NOT_RUN")
