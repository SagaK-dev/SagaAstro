"""Descriptive pixel features; no calibrated probability or class."""
from math import isfinite,hypot
from statistics import median

def summarize_features(frames,centroids,features):
    if not len(frames)==len(centroids)==len(features) or not frames:
        raise ValueError("nonempty equal length feature arrays required")
    if any(type(i) is not int or i<0 for i in frames) or any(b<=a for a,b in zip(frames,frames[1:])):
        raise ValueError("unordered frames")
    if any(len(p)!=2 or not all(isfinite(v) for v in p) for p in centroids):
        raise ValueError("invalid centroid")
    steps=[hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(centroids,centroids[1:])]
    path=sum(steps); displacement=hypot(centroids[-1][0]-centroids[0][0],centroids[-1][1]-centroids[0][1])
    lengths=[f["length_px"] for f in features]
    peaks=[f["peak_difference"] for f in features]
    if any(not isfinite(v) or v<0 for v in lengths+peaks):raise ValueError("invalid features")
    lin=[f["linearity"] for f in features if f["linearity"] is not None]
    if any(not isfinite(v) or not 0<=v<=1 for v in lin):raise ValueError("invalid linearity")
    return dict(observations=len(frames),frame_span=frames[-1]-frames[0]+1,
                missing_between=sum(b-a-1 for a,b in zip(frames,frames[1:])),
                path_px=path,displacement_px=displacement,
                path_straightness=displacement/path if path else None,
                median_step_px=median(steps) if steps else None,
                median_component_length_px=median(lengths),
                median_linearity=median(lin) if lin else None,
                peak_difference_range_adu=max(peaks)-min(peaks),
                classification="NOT_ESTABLISHED",probability=None,
                timing_basis="FRAME_INDEX_ONLY",photometric_calibration="NOT_ESTABLISHED")
