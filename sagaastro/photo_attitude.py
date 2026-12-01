"""Orientation-free, known-intrinsics photo attitude diagnostic.

The seed search never sees withheld image sources. Withheld correspondences
are nevertheless selected using the seed, so this is not independent truth.
"""
from dataclasses import asdict
from math import hypot
from .stars import extract_sources
from .optics import horizontal_to_enu
from .matching import PredictedPoint,associate
from .alignment import Correspondence,fit_attitude
from .sky_index import build_index,solve_index

def solve_photo_attitude(image,camera,references,*,gate_px=5,shared_index=None,seed_catalog_limit=None,_focal_proposal=None):
    import numpy as np
    extraction=extract_sources(image)
    sources=extraction.pop("sources")
    report=dict(method="ORIENTATION_FREE_KNOWN_INTRINSICS_V1",point_sources=[asdict(s) for s in sources],
        extraction=extraction,solution=None,diagnostic="ALIGNMENT_UNRESOLVED",seed=None,
        seed_source_indices=[],withheld_source_indices=[],training_matches=[],withheld_matches=[],
        calibration_state="NOT_ESTABLISHED",independent_validation="NOT_RUN")
    def fail(reason):
        report["diagnostic"]=reason
        return report
    if extraction["status"]!="POINT_SOURCE_CANDIDATES" or extraction["truncated"]:return fail("EXTRACTION_UNRESOLVED")
    usable=[i for i,s in enumerate(sources) if not s.saturated and camera.pixel_to_ray(s.x,s.y) is not None]
    if len(usable)<8:return fail("INSUFFICIENT_SOLVER_SOURCES")
    # Split by deterministic brightness rank BEFORE any hypothesis search.
    # Every third source withheld; sources past 12 seed slots also withheld.
    seed_ids=[i for rank,i in enumerate(usable) if rank%3!=2][:12]
    seed_set=set(seed_ids);hold_ids=[i for i in usable if i not in seed_set]
    report.update(seed_source_indices=seed_ids,withheld_source_indices=hold_ids)
    refs=list(references)
    if len(refs)<6:return fail("INSUFFICIENT_REFERENCE_STARS")
    if len(refs)>5000:return fail("SOLVER_CATALOG_LIMIT")
    try:
        seed_refs=refs if seed_catalog_limit is None else refs[:seed_catalog_limit]
        index=shared_index if shared_index is not None else build_index(seed_refs,max_stars=5000,neighbors=10,radius_deg=45,
            triangle_gate_deg=.10,max_triangles=200000)
        if tuple(index.ids)!=tuple(r['id'] for r in seed_refs):raise ValueError('shared index catalog mismatch')
        report["index_parameters"]=dict(index.parameters,omitted_triangles=index.omitted_triangles)
        if _focal_proposal is None:
            seed=solve_index(index,camera,[sources[i] for i in seed_ids],match_gate_deg=.18,max_hypotheses=4096)
        else:
            # Internal focal-search candidates use exactly the same source split.
            # Do not let projection filtering silently change the split.
            if _focal_proposal["seed_source_indices"]!=seed_ids:
                return fail("FOCAL_SEED_SPLIT_MISMATCH")
            seed=_focal_proposal["seed"]
            pairs=seed["best"]["associations"]
            a=[m["source_index"] for m in pairs];b=[m["catalog_id"] for m in pairs]
            if (seed["status"]!="HYPOTHESIS_ONLY" or not 4<=len(a)<=len(seed_ids)
                or len(set(a))!=len(a) or len(set(b))!=len(b)
                or any(type(i) is not int or not 0<=i<len(seed_ids) for i in a)
                or not set(b)<=set(index.ids)):
                return fail("INVALID_FOCAL_SEED")
            radial=_focal_proposal.get("proposal_kind")=="COARSE_RADIAL_INITIALIZER"
            report["method"]="RADIAL_FOCAL_FIXED_SEED_V1" if radial else "COMPETING_FOCAL_FIXED_SEED_V1"
            report["holdout_used_for_model_selection"]=not radial
    except ValueError as e:
        report["reason"]=str(e);return fail("SEED_SEARCH_UNRESOLVED")
    report["seed"]=seed
    if seed["status"]!="HYPOTHESIS_ONLY":return fail(seed["status"])
    best=seed["best"];matrix=np.asarray(best["rotation_camera_to_enu"],float)
    if len(best["associations"])<4:return fail("INSUFFICIENT_SEED_MATCHES")
    # The triangle hypothesis is initially fit on only three rays. Refit
    # all of its seed-only angular correspondences before the pixel gate.
    refs_by_id={r["id"]:r for r in refs}
    pairs=best["associations"]
    cam=np.asarray([camera.pixel_to_ray(sources[seed_ids[m["source_index"]]].x,sources[seed_ids[m["source_index"]]].y) for m in pairs])
    world=np.asarray([horizontal_to_enu(refs_by_id[m["catalog_id"]]["azimuth_deg"],refs_by_id[m["catalog_id"]]["altitude_deg"]) for m in pairs])
    u,_,vt=np.linalg.svd(world.T@cam);d=np.eye(3);d[2,2]=1 if np.linalg.det(u@vt)>0 else -1
    matrix=u@d@vt
    h,w=image.shape[:2]
    def projections(rotation):
        rows=[]
        for ref in refs:
            p=camera.ray_to_pixel(rotation.T@np.asarray(horizontal_to_enu(ref["azimuth_deg"],ref["altitude_deg"])))
            if p is not None and 0<=p[0]<w and 0<=p[1]<h:
                rows.append(PredictedPoint(ref["id"],*p,ref["azimuth_deg"],ref["altitude_deg"]))
        return rows
    def matched(rotation):
        return associate(sources,projections(rotation),gate_px)["matches"]
    matches=matched(matrix)
    by_source={m["source_index"]:m for m in matches}
    training=[];rejected=[]
    for m in best["associations"]:
        i=seed_ids[m["source_index"]]
        match=by_source.get(i)
        if match is None or match["catalog_id"]!=m["catalog_id"]:
            rejected.append(dict(source_index=i,catalog_id=m["catalog_id"]));continue
        training.append(match)
    report["rejected_seed_matches"]=rejected
    if len(training)<4 or 3*len(training)<2*len(best["associations"]):return fail("SEED_PIXEL_ASSOCIATION_CONFLICT")
    used={m["catalog_id"] for m in training};hold_set=set(hold_ids)
    withheld=[m for m in matches if m["source_index"] in hold_set and m["catalog_id"] not in used]
    report.update(training_matches=training,withheld_matches=withheld)
    if len(withheld)<2:return fail("INSUFFICIENT_WITHHELD_MATCHES")
    refs_by_id={r["id"]:r for r in refs}
    def corr(m):
        s=sources[m["source_index"]];r=refs_by_id[m["catalog_id"]]
        return Correspondence(s.x,s.y,r["azimuth_deg"],r["altitude_deg"])
    try:
        fit=fit_attitude(camera,list(map(corr,training)),list(map(corr,withheld)),
            max_holdout_rms_deg=.10,max_holdout_error_deg=.20)
    except ValueError as e:
        report["reason"]=str(e);return fail("FIT_REJECTED")
    report["solution"]=fit
    if fit["diagnostic"]!="WITHHELD_RESIDUAL_GATE_PASS":return fail(fit["diagnostic"])
    final={(m["source_index"],m["catalog_id"]) for m in matched(np.asarray(fit["rotation_camera_to_enu"]))}
    if any((m["source_index"],m["catalog_id"]) not in final for m in training+withheld):return fail("REFIT_ASSOCIATION_CONFLICT")
    report["diagnostic"]="WITHHELD_RESIDUAL_GATE_PASS"
    return report
