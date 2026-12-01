"""Conservative association of sampled moving-object predictions.

A sample coincidence is not a timestamp solution or confirmed identity.
The association graph includes every predicted reference star, even if
the star itself was not uniquely detected. No linking across sample gaps.
"""
from math import hypot,isfinite

def associate_moving(items,moving,sources,stellar,*,gate=5.,sample_scope):
    if not isfinite(gate) or not 0<gate<=20:raise ValueError("invalid moving gate")
    # All plausible star positions compete, including saturated/unmatched stars.
    star_pixels=[(p.x,p.y) for p in stellar.values()]
    near_star={i for i,s in enumerate(sources) if any(hypot(s.x-x,s.y-y)<=gate for x,y in star_pixels)}
    forward={};back={}
    for key,obj in moving.items():
        hits={}
        for sample in obj["samples"]:
            p=sample["pixel_xy"]
            if p is None:continue
            for i,s in enumerate(sources):
                if s.saturated:continue
                d=hypot(s.x-p[0],s.y-p[1])
                if d<=gate:hits.setdefault(i,[]).append(dict(utc=sample["utc"],residual_px=d))
        forward[key]=hits
        for i in hits:back.setdefault(i,set()).add(key)
    for item in items:
        i=item.get("source_index")
        if i is not None and i in back:
            item.update(status="AMBIGUOUS_MOVING_OBJECT_OVERLAP",detected_points=[],source_index=None)
    result=[]
    for key,obj in moving.items():
        pts=[s["pixel_xy"] for s in obj["samples"] if s["pixel_xy"] is not None]
        hits=forward[key];status="SAMPLED_PREDICTION_ONLY";detected=[];match=None
        if not pts:status="NO_IN_VIEW_SAMPLE_NOT_NONDETECTION"
        elif hits:
            if len(hits)!=1:status="AMBIGUOUS_MOVING_ASSOCIATION"
            else:
                i=next(iter(hits))
                if i in near_star or len(back[i])!=1:status="AMBIGUOUS_MOVING_ASSOCIATION"
                elif sample_scope=="EXACT_CALLER_TIME":
                    status="GEOMETRIC_POINT_CANDIDATE";detected=[[sources[i].x,sources[i].y]]
                    match=dict(source_index=i,sampled_matches=hits[i])
                else:
                    # A coincidence across unknown times is weaker than a match
                    # at an explicit epoch. Never claim an inferred timestamp.
                    status="SAMPLED_POINT_COINCIDENCE";detected=[[sources[i].x,sources[i].y]]
                    match=dict(source_index=i,sampled_matches=hits[i])
        result.append(dict(key=key,**obj,status=status,points=pts,segments=[],detected_points=detected,
                           association=match,identity="NOT_ESTABLISHED",time_solution="NOT_ESTABLISHED"))
    return result
