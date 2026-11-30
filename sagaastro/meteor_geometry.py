"""Diagnostic great-circle geometry in a single common ENU frame.

No sensor time, physical range, trajectory altitude or velocity is inferred.
"""
from math import isfinite
from .optics import horizontal_to_enu

def fit_great_circle(directions,*,min_span_deg=.05,max_span_deg=120,max_rms_deg=.2):
    import numpy as np
    if any(not isfinite(v) or v<=0 for v in (min_span_deg,max_span_deg,max_rms_deg)) or not min_span_deg<max_span_deg<180:
        raise ValueError("invalid angular track limits")
    dirs=list(directions)
    if not 3<=len(dirs)<=10000: raise ValueError("need 3–10000 ordered directions")
    raw=np.asarray(dirs,dtype=float)
    if raw.shape!=(len(dirs),3) or not np.isfinite(raw).all(): raise ValueError("invalid directions")
    norms=np.linalg.norm(raw,axis=1)
    if np.any(norms<1e-12): raise ValueError("zero direction")
    rays=raw/norms[:,None]
    _,s,vt=np.linalg.svd(rays,full_matrices=False)
    if s[1]/s[0]<1e-6: raise ValueError("degenerate track")
    normal=vt[-1]
    first=rays[0]-np.dot(rays[0],normal)*normal
    if np.linalg.norm(first)<1e-8: raise ValueError("undefined projected start")
    first/=np.linalg.norm(first)
    tangent=np.cross(normal,first)
    angles=np.unwrap(np.arctan2(rays@tangent,rays@first))
    if angles[-1]<angles[0]:
        normal=-normal;tangent=-tangent;angles=-angles
    phase=np.degrees(angles-angles[0])
    span=float(phase[-1])
    residual=np.degrees(np.arcsin(np.clip(np.abs(rays@normal),0,1)))
    rms=float(np.sqrt(np.mean(residual**2)))
    if not min_span_deg<=span<=max_span_deg:
        raise ValueError("track span outside diagnostic limits")
    if np.ptp(phase)>max_span_deg:
        raise ValueError("unwrapped track exceeds diagnostic limits")
    monotonic=bool(np.all(np.diff(phase)>=-.01))
    return dict(normal_enu=normal.tolist(),start_projected_enu=first.tolist(),
                forward_tangent_enu=tangent.tolist(),phase_deg=phase.tolist(),
                span_deg=span,cross_track_rms_deg=rms,cross_track_max_deg=float(residual.max()),
                motion_order="FORWARD_HEURISTIC" if monotonic else "AMBIGUOUS",
                diagnostic="GEOMETRY_GATE_PASS" if rms<=max_rms_deg and monotonic else "GEOMETRY_GATE_FAIL",
                frame="COMMON_LOCAL_ENU_DIAGNOSTIC",calibration_state="NOT_ESTABLISHED",
                physical_range_km=None,meteor_altitude_km=None,physical_velocity_km_s=None,
                orbit=None,classification="NOT_ESTABLISHED")

def radiant_geometry(track,azimuth_deg,altitude_deg,*,max_cross_deg=2,max_backtrack_deg=120):
    """Only compare a caller-supplied apparent radiant in the SAME local frame."""
    import numpy as np
    if track.get("diagnostic")!="GEOMETRY_GATE_PASS":
        return dict(status="TRACK_GEOMETRY_UNRESOLVED")
    if not 0<max_cross_deg<90 or not 0<max_backtrack_deg<180:
        raise ValueError("invalid radiant gates")
    ray=np.asarray(horizontal_to_enu(azimuth_deg,altitude_deg))
    n=np.asarray(track["normal_enu"]);start=np.asarray(track["start_projected_enu"])
    tangent=np.asarray(track["forward_tangent_enu"])
    cross=float(np.degrees(np.arcsin(np.clip(abs(ray@n),0,1))))
    phase=float(np.degrees(np.arctan2(ray@tangent,ray@start)))
    passed=cross<=max_cross_deg and -max_backtrack_deg<=phase<0
    return dict(status="GEOMETRIC_CANDIDATE" if passed else "GEOMETRIC_GATE_FAIL",
                cross_track_deg=cross,relative_phase_deg=phase,
                score_is_probability=False,membership="NOT_ESTABLISHED",
                radiant_frame="CALLER_SUPPLIED_COMMON_LOCAL_ENU")
