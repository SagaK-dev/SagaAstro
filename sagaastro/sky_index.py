"""Bounded spherical neighbor-triangle index for an explicit catalog subset.

No completeness guarantee: faint/omitted stars, neighbor limits, and search
budgets can cause misses. Index building is independent of camera orientation.
"""
from dataclasses import dataclass
from itertools import combinations
from bisect import bisect_left,bisect_right
from math import isfinite
from .optics import horizontal_to_enu

@dataclass
class SkyIndex:
    ids:tuple
    vectors:object
    signatures:tuple
    first:tuple
    parameters:dict
    omitted_triangles:int

def build_index(directions,*,max_stars=5000,neighbors=10,radius_deg=30,
                triangle_gate_deg=.08,max_triangles=200000):
    import numpy as np
    from scipy.spatial import cKDTree
    rows=list(directions)
    if type(max_stars) is not int or not 4<=max_stars<=10000 or not 4<=len(rows)<=max_stars:
        raise ValueError("catalog size outside index limits")
    if type(neighbors) is not int or not 3<=neighbors<=20 or not 0<radius_deg<90 or not 0<triangle_gate_deg<2 or type(max_triangles) is not int or not 1<=max_triangles<=500000:
        raise ValueError("invalid index parameters")
    ids=tuple(r["id"] for r in rows)
    if any(not isinstance(i,str) or not i.strip() for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("duplicate or invalid catalog IDs")
    vectors=np.asarray([horizontal_to_enu(r["azimuth_deg"],r["altitude_deg"]) for r in rows])
    tree=cKDTree(vectors)
    dist,indices=tree.query(vectors,k=min(neighbors+1,len(rows)),
                            distance_upper_bound=2*np.sin(np.radians(radius_deg)/2))
    seen=set(); sig=[]; omitted=0
    for i,near in enumerate(indices):
        js=[int(j) for j in near if j<len(rows) and j!=i]
        for j,k in combinations(js,2):
            key=tuple(sorted((i,j,k)))
            if key in seen: continue
            if len(seen)>=max_triangles:
                raise ValueError("triangle index budget exceeded; reduce catalog or neighbors")
            seen.add(key)
            ij,ik,jk=(float(np.degrees(np.arccos(np.clip(vectors[a]@vectors[b],-1,1)))) for a,b in ((i,j),(i,k),(j,k)))
            side=sorted(((jk,i),(ik,j),(ij,k)))
            lengths=tuple(a for a,_ in side)
            if lengths[-1]>radius_deg or lengths[0]<4*triangle_gate_deg or min(lengths[1]-lengths[0],lengths[2]-lengths[1])<4*triangle_gate_deg:
                omitted+=1;continue
            order=tuple(b for _,b in side)
            if abs(np.linalg.det(vectors[list(order)]))<1e-5:
                omitted+=1;continue
            sig.append((lengths,order))
    sig.sort()
    vectors.setflags(write=False)
    return SkyIndex(ids,vectors,tuple(sig),tuple(s[0][0] for s in sig),
                    dict(neighbors=neighbors,radius_deg=radius_deg,triangle_gate_deg=triangle_gate_deg,
                         max_triangles=max_triangles,indexed_stars=len(rows)),omitted)

def solve_index(index,camera,sources,*,match_gate_deg=.12,max_hypotheses=1024):
    """Search indexed triangles, score on supplied image sources; not holdout."""
    import numpy as np
    if not isfinite(match_gate_deg) or not 0<match_gate_deg<2 or type(max_hypotheses) is not int or not 1<=max_hypotheses<=4096:
        raise ValueError("invalid search limits")
    sources=list(sources)
    usable=[(i,s) for i,s in enumerate(sources) if not s.saturated]
    if not 4<=len(usable)<=16: raise ValueError("need 4–16 usable sources")
    rays=[camera.pixel_to_ray(s.x,s.y) for _,s in usable]
    if any(r is None for r in rays): raise ValueError("source outside projection")
    cam=np.asarray(rays); world=index.vectors
    angles=np.degrees(np.arccos(np.clip(cam@cam.T,-1,1)))
    gate=index.parameters["triangle_gate_deg"]
    threshold=np.cos(np.radians(match_gate_deg))
    candidates={};tested=0
    def report(status,best=None):
        return dict(status=status,best=best,hypotheses_tested=tested,
                    indexed_stars=len(index.ids),indexed_triangles=len(index.signatures),
                    calibration_state="NOT_ESTABLISHED",holdout_status="NOT_RUN",
                    completeness="NOT_ESTABLISHED")
    for i,j,k in combinations(range(len(cam)),3):
        side=sorted(((angles[j,k],i),(angles[i,k],j),(angles[i,j],k)))
        lengths=tuple(float(a) for a,_ in side);ci=[b for _,b in side]
        if lengths[0]<4*gate or min(lengths[1]-lengths[0],lengths[2]-lengths[1])<4*gate or abs(np.linalg.det(cam[ci]))<1e-5:
            continue
        lo=bisect_left(index.first,lengths[0]-gate);hi=bisect_right(index.first,lengths[0]+gate)
        for other,wi in index.signatures[lo:hi]:
            if max(abs(a-b) for a,b in zip(lengths,other))>gate: continue
            if tested>=max_hypotheses: return report("SEARCH_LIMIT")
            tested+=1
            u,_,vt=np.linalg.svd(world[list(wi)].T@cam[ci])
            d=np.eye(3);d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
            r=u@d@vt
            dots=(cam@r.T)@world.T;good=dots>=threshold
            pairs=tuple((a,int(np.flatnonzero(good[a])[0])) for a in range(len(cam))
                        if good[a].sum()==1 and good[:,int(np.flatnonzero(good[a])[0])].sum()==1)
            if len(pairs)<4: continue
            rms=float(np.sqrt(np.mean([np.degrees(np.arccos(np.clip(dots[a,b],-1,1)))**2 for a,b in pairs])))
            score=(len(pairs),-rms)
            if pairs not in candidates or score>candidates[pairs][0]: candidates[pairs]=(score,r)
    ranked=sorted(candidates.items(),key=lambda p:p[1][0],reverse=True)
    if not ranked:return report("NO_CONSENSUS")
    pairs,(score,r)=ranked[0]
    if any(other_score[0]>=score[0]-1 and not set(other)<=set(pairs) for other,(other_score,_) in ranked[1:]):return report("AMBIGUOUS_HYPOTHESES")
    return report("HYPOTHESIS_ONLY",dict(rotation_camera_to_enu=r.tolist(),rms_deg=-score[1],
                associations=[dict(source_index=usable[a][0],catalog_id=index.ids[b]) for a,b in pairs]))
