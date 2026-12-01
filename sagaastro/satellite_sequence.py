"""Discrete temporal consistency of already accepted per-photo satellite points.

No identity promotion, no continuous orbit interpolation, no inference of
capture order or cadence. Each image uses its own sky solution.
"""
from bisect import bisect_left,bisect_right
from datetime import timedelta
from math import isfinite
from .astronomy import _utc
from .satellite_window import SCOPE as LONG_SCOPE,COARSE_TOTAL,REFINE_TOTAL,MAX_WINDOW_S

POINT_STATES={"GEOMETRIC_POINT_CANDIDATE","SAMPLED_POINT_COINCIDENCE"}
SCOPES={"EXACT_CALLER_TIME","BOUNDED_SHORT_WINDOW_SAMPLES_NOT_CONTINUOUS",LONG_SCOPE}
MAX_SAMPLES=512
RESIDUAL_GATE_PX=2.

def validate_sequence(config,n):
    if not isinstance(config,dict) or set(config)!={"adjacent_gap_s"} or not 2<=n<=8:
        raise ValueError("sequence requires 2–8 explicitly ordered photos")
    gaps=config["adjacent_gap_s"]
    if not isinstance(gaps,list) or len(gaps)!=n-1:raise ValueError("one gap interval per adjacent photo pair required")
    for pair in gaps:
        if (not isinstance(pair,list) or len(pair)!=2 or
            any(type(x) not in (int,float) or not isfinite(x) for x in pair) or
            not .001<=pair[0]<=pair[1]<=600):
            raise ValueError("sequence gap bounds must be 0.001–600 seconds")
    return gaps

def _long_budget_state(report):
    """Validate bounded search metadata; never treat overflow as a rejection."""
    if report.get("satellite_sampling_scope")!=LONG_SCOPE:return False
    if report.get("status")!="CANDIDATE_LIST_AVAILABLE":return False
    audit=report.get("satellite_long_window")
    if not isinstance(audit,dict):raise ValueError("missing long-window search audit")
    c,r=audit["coarse_total"],audit["refined_total"]
    if (type(c) is not int or type(r) is not int or not 1<=c<=COARSE_TOTAL or not 0<=r<=REFINE_TOTAL
        or type(audit["any_refinement_truncated"]) is not bool):
        raise ValueError("invalid long-window budget audit")
    duration=(_utc(report["end_utc"])-_utc(report["start_utc"])).total_seconds()
    if not 120<duration<=MAX_WINDOW_S:raise ValueError("invalid long-window duration")
    return audit["any_refinement_truncated"]

def _sample_points(report,item):
    if (report.get("status")!="CANDIDATE_LIST_AVAILABLE" or
        report.get("satellite_sampling_scope") not in SCOPES or
        item.get("status") not in POINT_STATES or not item.get("point_eligible",True)):
        return []
    if len(item.get("detected_points",[]))!=1:return []
    matches=(item.get("association") or {}).get("sampled_matches",[])
    limit=MAX_SAMPLES
    if report["satellite_sampling_scope"]==LONG_SCOPE:
        if _long_budget_state(report) or item.get("window_budget_unresolved"):return []
        audit=item.get("window_search")
        if (not isinstance(audit,dict) or item.get("sampling_scope")!=LONG_SCOPE or audit.get("method")!=LONG_SCOPE
            or item["status"]!="SAMPLED_POINT_COINCIDENCE"
            or (item.get("association") or {}).get("basis")!="LONG_WINDOW_NONSTELLAR_SAMPLED_COINCIDENCE"):
            raise ValueError("invalid long-window point evidence")
        c,r=audit["coarse_count"],audit["refined_count"]
        if (type(c) is not int or type(r) is not int or not 1<=c<=COARSE_TOTAL or not 0<=r<=REFINE_TOTAL
            or c+r!=len(item["samples"]) or c>report["satellite_long_window"]["coarse_total"]
            or r>report["satellite_long_window"]["refined_total"]):
            raise ValueError("invalid long-window sample count")
        if audit["refinement"]["truncated"]:return []
        limit=c+r
    if not 1<=len(matches)<=limit: return []
    start,end=_utc(report["start_utc"]),_utc(report["end_utc"])
    valid={_utc(s["utc"]) for s in item["samples"] if s.get("status")=="PREDICTED" and s.get("pixel_xy") is not None}
    rows={}
    for m in matches:
        t=_utc(m["utc"]);e=m["residual_px"]
        if (type(e) not in (int,float) or not isfinite(e) or e<0 or t not in valid or not start<=t<=end):
            raise ValueError("invalid sampled association")
        if e<=RESIDUAL_GATE_PX:rows[t]=min(e,rows.get(t,e))
    return sorted(rows.items())

def _paths(layers,gaps):
    """Count complete sampled paths and recover every viable time per layer.

    Prefix sums avoid enumeration; integer counts are exact within the
    8-photo / bounded per-photo sample limit. Backward pass excludes dead-end prefixes.
    """
    times=[[x[0] for x in row] for row in layers]
    forward=[[1]*len(times[0])]
    for i,(lo,hi) in enumerate(gaps):
        before=times[i];prefix=[0]
        for n in forward[-1]:prefix.append(prefix[-1]+n)
        low,high=timedelta(seconds=lo),timedelta(seconds=hi)
        forward.append([prefix[bisect_right(before,t-low)]-prefix[bisect_left(before,t-high)] for t in times[i+1]])
    count=sum(forward[-1]);back=[True]*len(times[-1]);viable=[None]*len(times)
    viable[-1]=[j for j,n in enumerate(forward[-1]) if n]
    for i in range(len(gaps)-1,-1,-1):
        lo,hi=map(lambda v:timedelta(seconds=v),gaps[i]);after=times[i+1];prefix=[0]
        for b in back:prefix.append(prefix[-1]+int(b))
        back=[prefix[bisect_right(after,t+hi)]>prefix[bisect_left(after,t+lo)] for t in times[i]]
        viable[i]=[j for j,b in enumerate(back) if b and forward[i][j]]
    return count,viable

def correlate_satellite_sequence(reports,config):
    reports=list(reports);gaps=validate_sequence(config,len(reports))
    if len({r["source_sha256"] for r in reports})!=len(reports):raise ValueError("duplicate sequence photo bytes")
    if any(r["site"]!=reports[0]["site"] for r in reports):raise ValueError("sequence requires one explicit observing site")
    base=dict(method="DISCRETE_SATELLITE_SEQUENCE_V1",adjacent_gap_s=gaps,
        order="CALLER_DECLARED_PHOTO_ORDER",residual_gate_px=RESIDUAL_GATE_PX,
        source_sha256=[r["source_sha256"] for r in reports],site=reports[0]["site"],
        identity="NOT_ESTABLISHED",time_solution="NOT_ESTABLISHED",
        continuous_coverage="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED",
        coverage="SUPPLIED_TLES_AND_ACCEPTED_POINT_SAMPLES_ONLY")
    unresolved_photos=[i+1 for i,r in enumerate(reports) if _long_budget_state(r)]
    alignment_unresolved=[i+1 for i,r in enumerate(reports) if r.get("satellite_sampling_scope")==LONG_SCOPE
                          and r.get("status")!="CANDIDATE_LIST_AVAILABLE"]
    base.update(photo_sampling_scopes=[r.get("satellite_sampling_scope") for r in reports],
        unresolved_long_window_photos=unresolved_photos,unresolved_long_window_alignment_photos=alignment_unresolved)
    by_photo=[]
    for r in reports:
        sats={}
        for item in r["items"]:
            if item["kind"]!="SATELLITE":continue
            key=item["key"]
            if key in sats:raise ValueError("duplicate satellite key")
            sats[key]=item
        if len(sats)>16:raise ValueError("satellite sequence catalog limit")
        by_photo.append(sats)
    keys=sorted(set().union(*(set(s) for s in by_photo)));trials=[]
    for key in keys:
        items=[s.get(key) for s in by_photo]
        hashes={x["tle_sha256"] for x in items if x is not None}
        trial=dict(key=key,status="INCOMPLETE_POINT_EVIDENCE",sample_counts=[],compatible_path_count=0,photos=[])
        if any(x is None for x in items) or len(hashes)!=1:
            trial["status"]="MISSING_OR_DIFFERENT_TLE";trials.append(trial);continue
        trial["tle_sha256"]=next(iter(hashes))
        layers=[_sample_points(r,x) for r,x in zip(reports,items)]
        trial["sample_counts"]=[len(row) for row in layers]
        if all(layers):
            count,viable=_paths(layers,gaps)
            trial["compatible_path_count"]=count
            trial["status"]="SAMPLED_SEQUENCE_COMPATIBLE" if count else "NO_COMPATIBLE_SAMPLED_TIMES"
            trial["photos"]=[dict(photo=i+1,source_sha256=reports[i]["source_sha256"],
                detected_point=items[i]["detected_points"][0],
                compatible_samples=[dict(utc=layers[i][j][0].isoformat(),residual_px=layers[i][j][1]) for j in ids])
                for i,ids in enumerate(viable)]
        trials.append(trial)
    passed=[x["key"] for x in trials if x["compatible_path_count"]]
    # Additional cross-photo inference is allowed only when the same supplied
    # satellite catalog was evaluated in every photo. Legacy accepted-point
    # correlation remains available when no ambiguous recovery is requested.
    competition=_resolve_competition(reports,by_photo,gaps) if not (unresolved_photos or alignment_unresolved) else None
    base["competition_resolution"]=competition
    # An unfinished broad search may hide a competing complete sequence.
    # Preserve diagnostics but do not publish a unique/selected sequence.
    status=("SEQUENCE_ALIGNMENT_UNRESOLVED" if alignment_unresolved else
            "SEQUENCE_SEARCH_BUDGET_UNRESOLVED" if unresolved_photos else
            "UNIQUE_SAMPLED_SEQUENCE_CANDIDATE" if len(passed)==1 else
            "COMPETING_SAMPLED_SEQUENCES" if passed else "NO_COMPLETE_SAMPLED_SEQUENCE")
    if competition and competition["status"]=="UNIQUE_ANCHORED_SAMPLED_COMPETITION_CANDIDATE":
        status=competition["status"];passed=competition["candidate_keys"]
    elif competition and competition["status"]=="COMPETING_WIDE_GATE_SEQUENCES":
        status=competition["status"];passed=[]
    elif competition and passed:
        # A legacy accepted-only path is not unique when unresolved
        # competition evidence is present in the same photo series.
        status="SEQUENCE_COMPETITION_UNRESOLVED";passed=[]
    return dict(base,status=status,candidate_keys=[] if unresolved_photos or alignment_unresolved else passed,trials=trials)


def _wide_hypothesis(report,item):
    """Validate full retained wide-gate evidence against sampled pixels."""
    if report.get("status")!="CANDIDATE_LIST_AVAILABLE" or report.get("satellite_sampling_scope") not in SCOPES:return None
    h=item.get("sequence_point_hypothesis")
    if h is None:return None
    if (h.get("policy")!="SINGLE_NONSTELLAR_SATELLITE_ONLY_WIDE_GATE_V1" or
        h.get("gate_px")!=5. or h.get("stellar_conflict_count")!=0 or
        not item.get("point_eligible",True) or item.get("window_budget_unresolved") or
        item["status"] not in POINT_STATES|{"AMBIGUOUS_MOVING_ASSOCIATION","SAMPLED_PREDICTION_ONLY"}):
        return None
    point=h["point"];i=h["source_index"]
    if type(i) is not int or i<0 or len(point)!=2 or any(type(v) not in (int,float) or not isfinite(v) for v in point):
        raise ValueError("invalid sequence hypothesis point")
    limit=MAX_SAMPLES
    if report["satellite_sampling_scope"]==LONG_SCOPE:
        a=item["window_search"];c,r=a["coarse_count"],a["refined_count"]
        if (a["method"]!=LONG_SCOPE or a["refinement"]["truncated"] or
            type(c) is not int or type(r) is not int or not 1<=c<=COARSE_TOTAL or not 0<=r<=REFINE_TOTAL
            or c+r!=len(item["samples"]) or c>report["satellite_long_window"]["coarse_total"]
            or r>report["satellite_long_window"]["refined_total"]):return None
        limit=c+r
    samples=item["samples"];matches=h["sampled_matches"]
    if not 1<=len(samples)<=limit or not 1<=len(matches)<=limit:return None
    from math import hypot
    start,end=_utc(report["start_utc"]),_utc(report["end_utc"])
    valid={_utc(s["utc"]):s["pixel_xy"] for s in samples if s["status"]=="PREDICTED" and s["pixel_xy"] is not None}
    # Check completeness as well as the claimed residual, not just the list.
    expected={t:hypot(p[0]-point[0],p[1]-point[1]) for t,p in valid.items()}
    expected={t:e for t,e in expected.items() if e<=5.}
    observed={}
    for m in matches:
        t=_utc(m["utc"]);e=m["residual_px"]
        if (t in observed or t not in expected or not start<=t<=end or
            type(e) not in (int,float) or not isfinite(e) or abs(e-expected[t])>1e-8):
            raise ValueError("invalid wide-gate sample evidence")
        observed[t]=e
    if observed.keys()!=expected.keys():raise ValueError("incomplete wide-gate sample evidence")
    return dict(point=point,source_index=i,rivals=h["other_moving_keys"],samples=sorted(observed.items()))

def _stellar_only_excluded(item):
    """A full diagnostic may establish there is no eligible nonstellar hit.

    Do not infer that the satellite is absent: only reject these point
    hypotheses. Require strong stellar proximity and no tight satellite hit.
    """
    d=item.get("point_association_diagnostics") or {}
    rows=d.get("sources",[])
    return (d.get("sources_truncated") is False and 0<len(rows)==d.get("source_count")
            and all(r["stellar_conflicts"]["count"]>0 and r["stellar_conflicts"]["nearest"]
                    and r["stellar_conflicts"]["nearest"][0]["residual_px"]<=.5
                    and r["minimum_residual_px"]>RESIDUAL_GATE_PX and not r["other_moving_keys"]
                    for r in rows))

def _resolve_competition(reports,by_photo,gaps):
    # Opt in only for actual ambiguous per-image satellite evidence. Require
    # one independently accepted anchor and all candidate orbit hypotheses.
    if not any(x["status"]=="AMBIGUOUS_MOVING_ASSOCIATION" and x.get("sequence_point_hypothesis")
               for s in by_photo for x in s.values()):return None
    catalogs=[{k:x["tle_sha256"] for k,x in s.items()} for s in by_photo]
    base=dict(method="ANCHORED_WIDE_GATE_SEQUENCE_V1",identity="NOT_ESTABLISHED",
        time_solution="NOT_ESTABLISHED",candidate_keys=[],trials=[])
    if any(c!=catalogs[0] for c in catalogs[1:]):
        return dict(base,status="DIFFERENT_SATELLITE_CATALOGS")
    evidence=[{k:_wide_hypothesis(r,x) for k,x in s.items()} for r,s in zip(reports,by_photo)]
    # An ambiguous satellite without a complete representable hypothesis
    # is not disproved. This includes ambiguity at a different source.
    base["excluded_stellar_only"]=[]
    for i,(s,layer) in enumerate(zip(by_photo,evidence),1):
        for k,x in s.items():
            if x["status"]!="AMBIGUOUS_MOVING_ASSOCIATION" or layer[k] is not None:continue
            if _stellar_only_excluded(x):
                base["excluded_stellar_only"].append(dict(photo=i,key=k,
                    reason="ALL_HITS_WITHIN_0.5PX_OF_STAR_AND_OUTSIDE_2PX_SATELLITE_GATE"))
            else:return dict(base,status="UNREPRESENTED_COMPETING_HYPOTHESIS")
    # A rival that hit the same point but cannot be represented by the
    # restricted hypothesis policy is unresolved, not disproved.
    for s,layer in zip(by_photo,evidence):
        for k,h in layer.items():
            if h is None:continue
            for rival in h["rivals"]:
                other=layer.get(rival)
                if other is None or other["source_index"]!=h["source_index"] or k not in other["rivals"]:
                    return dict(base,status="UNREPRESENTED_COMPETING_HYPOTHESIS")
    for k in sorted(catalogs[0]):
        hs=[layer[k] for layer in evidence]
        layers=[h["samples"] if h else [] for h in hs]
        anchors=[i+1 for i,s in enumerate(by_photo) if s[k]["status"] in POINT_STATES and
                 hs[i] is not None and _sample_points(reports[i],s[k])]
        tight=[[(t,e) for t,e in row if e<=RESIDUAL_GATE_PX] for row in layers]
        wide_count=_paths(layers,gaps)[0] if all(layers) else 0
        count,viable=_paths(tight,gaps) if all(tight) else (0,[[] for _ in tight])
        base["trials"].append(dict(key=k,wide_path_count=wide_count,tight_path_count=count,
            anchor_photos=anchors,photo_sample_counts=[len(x) for x in layers],
            photos=[dict(photo=i+1,point=hs[i]["point"] if hs[i] else None,
                compatible_samples=[dict(utc=tight[i][j][0].isoformat(),residual_px=tight[i][j][1]) for j in ids])
                for i,ids in enumerate(viable)]))
    wide=[x for x in base["trials"] if x["wide_path_count"]]
    if len(wide)>1:return dict(base,status="COMPETING_WIDE_GATE_SEQUENCES")
    if len(wide)==1 and wide[0]["tight_path_count"] and wide[0]["anchor_photos"]:
        return dict(base,status="UNIQUE_ANCHORED_SAMPLED_COMPETITION_CANDIDATE",candidate_keys=[wide[0]["key"]])
    return dict(base,status="NO_ANCHORED_UNIQUE_COMPETITION_CANDIDATE")
