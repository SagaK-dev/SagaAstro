"""Conservative association of sampled moving-object predictions.

A sample coincidence is not a timestamp solution or confirmed identity.
The association graph includes every predicted reference star, even if
the star itself was not uniquely detected. No linking across sample gaps.
"""
from math import hypot,isfinite

def local_precision_evidence(sources,stellar,training,withheld):
    """Final pixel residuals for the actual fitted associations.

    Not a statistical uncertainty bound. Require the candidate to be
    interpolated inside the training and withheld convex hulls separately.
    """
    import numpy as np
    from scipy.spatial import ConvexHull,QhullError
    from math import hypot
    groups=[];used=set();maximum=0.
    for matches,minimum in ((training,6),(withheld,3)):
        if len(matches)<minimum:return None
        coords=[];ids=set()
        for m in matches:
            i=m["source_index"];key=m["catalog_id"]
            if i in used or key in ids or key not in stellar:return None
            used.add(i);ids.add(key)
            s=sources[i];p=stellar[key];e=hypot(s.x-p.x,s.y-p.y)
            if not isfinite(e) or e>.5:return None
            maximum=max(maximum,e);coords.append([p.x,p.y])
        try:groups.append(ConvexHull(np.asarray(coords,float)).equations.tolist())
        except QhullError:return None
    return dict(training_count=len(training),withheld_count=len(withheld),max_reprojection_px=maximum,
                used_source_indices=sorted(used),hulls=groups)

def _tight_satellite_point(obj,evidence,precision,sample_scope):
    if (precision is None or sample_scope!="EXACT_CALLER_TIME" or obj["kind"]!="SATELLITE"
            or not obj.get("point_eligible") or evidence["other_moving_keys"]
            or evidence["source_index"] in precision["used_source_indices"]
            or evidence["minimum_residual_px"]>.5):
        return False
    path=obj.get("exposure_path_px")
    if not path or len(path)!=5 or max(hypot(p[0]-path[2][0],p[1]-path[2][1]) for p in path)>.25:return False
    rivals=evidence["stellar_conflicts"]
    if not rivals["count"] or rivals["nearest"][0]["residual_px"]<=3.:return False
    x,y=evidence["point"]
    return all(all(a*x+b*y+c<=-1. for a,b,c in hull) for hull in precision["hulls"])

def associate_moving(items,moving,sources,stellar,*,gate=5.,sample_scope,precision=None):
    if not isfinite(gate) or not 0<gate<=20:raise ValueError("invalid moving gate")
    # All plausible star positions compete, including saturated/unmatched stars.
    star_pixels=[(key,p.x,p.y) for key,p in stellar.items()]
    # Compute detailed stellar conflicts only for actual moving-point hits.
    # Keep counts for all rivals, but cap each displayed list at eight.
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
    star_conflicts={}
    for i in back:
        s=sources[i]
        rivals=sorted((hypot(s.x-x,s.y-y),key) for key,x,y in star_pixels
                      if hypot(s.x-x,s.y-y)<=gate)
        star_conflicts[i]=dict(count=len(rivals),nearest=[dict(catalog_id=k,residual_px=d) for d,k in rivals[:8]])
    from .satellite_window import SCOPE as LONG_SCOPE
    long_keys={key for key,obj in moving.items() if obj.get("sampling_scope")==LONG_SCOPE}
    for item in items:
        i=item.get("source_index")
        # A broad satellite sweep crossing a catalog star is not evidence
        # that its independently matched stellar point is a moving object.
        if i is not None and i in back and back[i]-long_keys:
            item.update(status="AMBIGUOUS_MOVING_OBJECT_OVERLAP",detected_points=[],source_index=None)
    result=[]
    for key,obj in moving.items():
        pts=[s["pixel_xy"] for s in obj["samples"] if s["pixel_xy"] is not None]
        hits=forward[key];status="SAMPLED_PREDICTION_ONLY";detected=[];match=None
        evidence=[]
        for i in sorted(hits):
            evidence.append(dict(source_index=i,point=[sources[i].x,sources[i].y],
                minimum_residual_px=min(x["residual_px"] for x in hits[i]),
                stellar_conflicts=star_conflicts[i],
                other_moving_keys=sorted(back[i]-{key})))
        reasons=[]
        if len(hits)>1:reasons.append("MULTIPLE_POINT_SOURCES")
        if any(e["stellar_conflicts"]["count"] for e in evidence):reasons.append("CATALOG_STAR_PROXIMITY")
        if any(e["other_moving_keys"] for e in evidence):reasons.append("COMPETING_MOVING_OBJECT")
        tight=(len(evidence)==1 and _tight_satellite_point(obj,evidence[0],precision,sample_scope))
        diagnostics=dict(gate_px=gate,point_eligible=obj.get("point_eligible",True),
            tight_exact_satellite_gate_passed=tight,
            tight_gate_policy="MAX_FINAL_STELLAR_RESIDUAL_0.5PX_TARGET_0.5PX_STAR_GT_3PX_TWO_HULLS_EXPOSURE_0.25PX",
            local_precision_evidence=precision if tight else None,
            source_count=len(evidence),sources=evidence[:16],sources_truncated=len(evidence)>16,
            conflict_reasons=reasons,policy="ALL_CATALOG_STARS_RETAINED")
        if key in long_keys:
            # All broad-gate nonstellar sources must compete, even when only
            # one reaches the tighter 2px reporting threshold.
            free=[e for e in evidence if not e["stellar_conflicts"]["count"]]
            diagnostics["nonstellar_source_count"]=len(free)
            diagnostics["policy"]="LONG_WINDOW_NONSTELLAR_COINCIDENCE_ONLY"
            if obj.get("window_budget_unresolved"):status="WINDOW_REFINEMENT_BUDGET_UNRESOLVED"
            elif not pts:status="NO_IN_VIEW_SAMPLE_NOT_NONDETECTION"
            elif len(free)>1 or any(e["other_moving_keys"] for e in free):status="AMBIGUOUS_MOVING_ASSOCIATION"
            elif len(free)==1:
                e=free[0];i=e["source_index"]
                if e["minimum_residual_px"]<=2.:
                    status="SAMPLED_POINT_COINCIDENCE";detected=[[sources[i].x,sources[i].y]]
                    match=dict(source_index=i,sampled_matches=[m for m in hits[i] if m["residual_px"]<=2.],
                        basis="LONG_WINDOW_NONSTELLAR_SAMPLED_COINCIDENCE")
            elif evidence:status="AMBIGUOUS_MOVING_ASSOCIATION"
        elif not pts:status="NO_IN_VIEW_SAMPLE_NOT_NONDETECTION"
        elif not obj.get("point_eligible",True):status="EXPOSURE_PATH_UNRESOLVED"
        elif hits:
            if len(hits)!=1:status="AMBIGUOUS_MOVING_ASSOCIATION"
            else:
                i=next(iter(hits))
                if (star_conflicts[i]["count"] or len(back[i])!=1) and not tight:status="AMBIGUOUS_MOVING_ASSOCIATION"
                elif sample_scope=="EXACT_CALLER_TIME":
                    status="GEOMETRIC_POINT_CANDIDATE";detected=[[sources[i].x,sources[i].y]]
                    match=dict(source_index=i,sampled_matches=hits[i],
                        basis="TIGHT_EXACT_SATELLITE_POINT_GEOMETRY" if tight else "UNIQUE_WIDE_GATE")
                else:
                    # A coincidence across unknown times is weaker than a match
                    # at an explicit epoch. Never claim an inferred timestamp.
                    status="SAMPLED_POINT_COINCIDENCE";detected=[[sources[i].x,sources[i].y]]
                    match=dict(source_index=i,sampled_matches=hits[i])
        # Retain *unselected* wide-gate evidence only for a single nonstellar
        # point with satellite-only rivals. A sequence must evaluate these
        # rival paths, not reinterpret them as individual photo detections.
        hypothesis=None
        free=[e for e in evidence if not e["stellar_conflicts"]["count"]]
        if (obj["kind"]=="SATELLITE" and obj.get("point_eligible",True)
            and not obj.get("window_budget_unresolved") and len(free)==1
            and (key in long_keys or len(evidence)==1)
            and status in ("AMBIGUOUS_MOVING_ASSOCIATION","SAMPLED_POINT_COINCIDENCE","GEOMETRIC_POINT_CANDIDATE","SAMPLED_PREDICTION_ONLY")):
            e=free[0];i=e["source_index"]
            if all(k in moving and moving[k]["kind"]=="SATELLITE" and moving[k].get("point_eligible",True)
                   and not moving[k].get("window_budget_unresolved") for k in e["other_moving_keys"]):
                hypothesis=dict(policy="SINGLE_NONSTELLAR_SATELLITE_ONLY_WIDE_GATE_V1",source_index=i,
                    point=e["point"],stellar_conflict_count=0,other_moving_keys=e["other_moving_keys"],
                    sampled_matches=hits[i],gate_px=gate)
        result.append(dict(key=key,**obj,status=status,points=pts,segments=[],detected_points=detected,
                           sequence_point_hypothesis=hypothesis,
                           association=match,point_association_diagnostics=diagnostics,
                           identity="NOT_ESTABLISHED",time_solution="NOT_ESTABLISHED"))
    return result

def associate_trails(items,extraction,*,gate=5.):
    """Full sampled exposure chord only; unordered observed endpoints.
    Does not bridge missing predictions or classify an unknown feature.
    """
    from .target_search import chord_error,line_matches,distance
    if extraction["status"]!="LINEAR_FEATURE_CANDIDATES" or extraction["truncated"]:return
    lines=extraction["candidates"];by_object={};back={}
    for obj in items:
        if obj["kind"]!="SATELLITE" or obj.get("point_eligible",True):continue
        path=obj.get("exposure_path_px")
        if path is None or distance(path[0],path[-1])<15 or max(chord_error(path[0],path[-1],p) for p in path)>gate/2:continue
        hits=line_matches(path,lines,gate);by_object[obj["key"]]=hits
        for i in hits:back.setdefault(i,set()).add(obj["key"])
    for obj in items:
        if obj["key"] not in by_object:continue
        hits=by_object[obj["key"]]
        if not hits:obj["status"]="NO_UNIQUE_LINE_CANDIDATE_NOT_NONDETECTION";continue
        if len(hits)!=1 or len(back[hits[0]])!=1:
            obj["status"]="AMBIGUOUS_LINE_ASSOCIATION";continue
        i=hits[0]
        obj.update(status="GEOMETRIC_LINE_CANDIDATE",association=dict(line_index=i,feature=lines[i]),
            detected_segments=[lines[i]["axis_endpoints_xy"]],segments=[[a,b] for a,b in zip(obj["exposure_path_px"],obj["exposure_path_px"][1:])])
