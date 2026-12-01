"""Explicit bounded downsampling with pixel-center coordinate mapping."""
from math import sqrt,isfinite

MAX_SOURCE_PIXELS=48_000_000
MAX_ANALYSIS_PIXELS=16_000_000

def validate_limit(limit):
    if limit is not None and (type(limit) is not int or not 1024<=limit<=MAX_ANALYSIS_PIXELS):
        raise ValueError("analysis pixel limit must be 1024–16000000")

def resize_analysis(image,limit):
    import cv2
    validate_limit(limit)
    h,w=image.shape[:2]
    if limit is None or w*h<=limit:
        return image,dict(method="IDENTITY",source_width=w,source_height=h,analysis_width=w,analysis_height=h,
                          scale_x=1.,scale_y=1.,coordinate_convention="ZERO_BASED_PIXEL_CENTERS")
    scale=sqrt(limit/(w*h))
    aw=max(1,int(w*scale));ah=max(1,int(h*scale))
    if aw*ah>limit:raise ValueError("invalid resized geometry")
    out=cv2.resize(image,(aw,ah),interpolation=cv2.INTER_AREA)
    return out,dict(method="INTER_AREA",source_width=w,source_height=h,analysis_width=aw,analysis_height=ah,
                    scale_x=w/aw,scale_y=h/ah,coordinate_convention="ZERO_BASED_PIXEL_CENTERS")

def source_xy(x,y,geometry):
    if not all(isfinite(v) for v in (x,y)):raise ValueError("nonfinite pixel")
    return [(x+.5)*geometry["scale_x"]-.5,(y+.5)*geometry["scale_y"]-.5]

def annotate_source_coordinates(points,streaks,geometry):
    for p in points:p["source_xy"]=source_xy(p["x"],p["y"],geometry)
    for s in streaks:
        s["source_center_xy"]=source_xy(*s["center_xy"],geometry)
        s["source_axis_endpoints_xy"]=[source_xy(*p,geometry) for p in s["axis_endpoints_xy"]]
