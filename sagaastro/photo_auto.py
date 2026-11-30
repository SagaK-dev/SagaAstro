"""Bounded translation-seeded automatic point association for photo pairs."""
from math import isfinite
from .stars import extract_sources

def auto_landmarks(reference,moving,*,gate_px=2.,max_shift_px=256.,max_sources=40):
    import numpy as np
    if not all(isfinite(v) and v>0 for v in (gate_px,max_shift_px)) or not 1<=gate_px<=5 or type(max_sources) is not int or not 9<=max_sources<=60:
        raise ValueError("invalid automatic association bounds")
    def points(image):
        r=extract_sources(image,max_sources=max_sources)
        if r["status"]!="POINT_SOURCE_CANDIDATES":raise ValueError("point extraction unresolved")
        return np.asarray([(s.x,s.y) for s in r["sources"] if not s.saturated],dtype=float)
    a,b=points(reference),points(moving)
    if min(len(a),len(b))<9:raise ValueError("need at least nine unsaturated points in both photos")
    hypotheses={}
    for shift in (a[:,None,:]-b[None,:,:]).reshape(-1,2):
        if np.linalg.norm(shift)>max_shift_px:continue
        distance=np.linalg.norm(a[:,None,:]-(b[None,:,:]+shift),axis=2)
        near=distance<=gate_px
        pairs=tuple((int(i),int(j)) for i,j in zip(*np.nonzero(near)) if near[i].sum()==1 and near[:,j].sum()==1)
        if len(pairs)<9:continue
        error=float(np.sqrt(np.mean([distance[i,j]**2 for i,j in pairs])))
        if pairs not in hypotheses or error<hypotheses[pairs]:hypotheses[pairs]=error
    ranked=sorted(hypotheses,key=lambda k:(-len(k),hypotheses[k],k))
    if not ranked:raise ValueError("no sufficient translation association")
    best=ranked[0]
    # Similar subsets are possible under noise. Refuse competing identities,
    # not merely a neighboring translation that retains the same identities.
    for other in ranked[1:]:
        if len(other)<len(best)-1:break
        if len(set(best)&set(other))<min(len(best),len(other))-.5:
            raise ValueError("ambiguous automatic translation association")
    rows=[dict(reference_xy=a[i].tolist(),moving_xy=b[j].tolist()) for i,j in best]
    hold=rows[::3];train=[r for i,r in enumerate(rows) if i%3]
    return dict(training=train,holdout=hold),dict(method="BOUNDED_TRANSLATION_MUTUAL_UNIQUE",
        sources_reference=len(a),sources_moving=len(b),matched=len(rows),gate_px=gate_px,
        max_shift_px=max_shift_px,max_sources=max_sources,hypotheses=len(hypotheses),
        association_status="TENTATIVE",holdout_identity_independent=False)
