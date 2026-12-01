"""Bounded scalene-triangle similarity hypotheses, not independent identity."""
from itertools import combinations
from math import isfinite

def match_similarity(a,b,*,gate_px=2.,max_hypotheses=4096,seed_sources=16):
    import numpy as np
    a=np.asarray(a,dtype=float);b=np.asarray(b,dtype=float)
    if any(z.ndim!=2 or z.shape[1]!=2 or not 9<=len(z)<=60 or not np.isfinite(z).all() for z in (a,b)):
        raise ValueError("need 9–60 finite point sources")
    if not isfinite(gate_px) or not 1<=gate_px<=5 or type(max_hypotheses) is not int or not 1<=max_hypotheses<=8192 or type(seed_sources) is not int or not 9<=seed_sources<=20:
        raise ValueError("invalid similarity search limits")
    def triangles(z):
        result=[]
        for ids in combinations(range(min(len(z),seed_sources)),3):
            p=z[list(ids)]
            # Opposite side length gives an invariant vertex ordering.
            lengths=np.linalg.norm(p[[1,2,0]]-p[[2,0,1]],axis=1)
            order=np.argsort(lengths);s=lengths[order]
            cross=abs(float(np.linalg.det(np.stack((p[1]-p[0],p[2]-p[0])))))
            if s[0]<12 or min(np.diff(s))<.04*s[-1] or cross<.08*s[-1]**2:continue
            result.append((s[:2]/s[-1],p[order]))
        return result
    aa,bb=triangles(a),triangles(b)
    if not aa or not bb:raise ValueError("no usable scalene triangle seeds")
    sig=np.asarray([q[0] for q in bb])
    hypotheses={};evaluated=0
    for signature,ref in aa:
        for i in np.flatnonzero(np.max(np.abs(sig-signature),axis=1)<=.015):
            mov=bb[i][1]
            u=mov[:,0]+1j*mov[:,1];v=ref[:,0]+1j*ref[:,1];c=u-u.mean()
            k=np.vdot(c,v-v.mean())/np.vdot(c,c);t=v.mean()-k*u.mean()
            if not .5<=abs(k)<=2:continue
            if np.max(np.abs(k*u+t-v))>gate_px:continue
            evaluated+=1
            if evaluated>max_hypotheses:raise ValueError("similarity hypothesis budget exhausted")
            predicted=k*(b[:,0]+1j*b[:,1])+t
            dist=np.abs((a[:,0]+1j*a[:,1])[:,None]-predicted[None,:])
            near=dist<=gate_px
            pairs=tuple((int(x),int(y)) for x,y in zip(*np.nonzero(near)) if near[x].sum()==1 and near[:,y].sum()==1)
            if len(pairs)<9:continue
            error=float(np.sqrt(np.mean([dist[x,y]**2 for x,y in pairs])))
            hypotheses[pairs]=min(error,hypotheses.get(pairs,float("inf")))
    ranked=sorted(hypotheses,key=lambda k:(-len(k),hypotheses[k],k))
    if not ranked:raise ValueError("no sufficient similarity association")
    best=ranked[0]
    for other in ranked[1:]:
        if len(other)<len(best)-1:break
        if not (set(other)<=set(best) or set(best)<=set(other)):
            raise ValueError("ambiguous similarity association")
    return best,dict(triangles_reference=len(aa),triangles_moving=len(bb),evaluated_hypotheses=evaluated,
                     distinct_associations=len(hypotheses),max_hypotheses=max_hypotheses,seed_sources=seed_sources)

def similarity_landmarks(reference,moving,*,gate_px=2.,max_sources=40):
    from .stars import extract_sources
    def points(image):
        r=extract_sources(image,max_sources=max_sources)
        if r["status"]!="POINT_SOURCE_CANDIDATES":raise ValueError("point extraction unresolved")
        return [(s.x,s.y) for s in r["sources"] if not s.saturated]
    a,b=points(reference),points(moving)
    pairs,meta=match_similarity(a,b,gate_px=gate_px)
    rows=[dict(reference_xy=list(a[i]),moving_xy=list(b[j])) for i,j in pairs]
    return dict(training=[r for i,r in enumerate(rows) if i%3],holdout=rows[::3]),dict(
        method="BOUNDED_SCALENE_TRIANGLE_SIMILARITY",matched=len(rows),sources_reference=len(a),sources_moving=len(b),
        association_status="TENTATIVE",holdout_identity_independent=False,gate_px=gate_px,**meta)
