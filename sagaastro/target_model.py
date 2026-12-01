"""Explicit known-intrinsics model creation for photo target search."""
from dataclasses import asdict
from pathlib import Path
from .distortion import DistortedCamera
from .optics import Orientation
from .events import write_json

def make_model(camera,orientation=None):
    if not isinstance(camera,dict) or not {"focal_px","cx","cy"}<=set(camera):raise ValueError("explicit focal length in pixels and principal point required")
    model=DistortedCamera(**camera)
    if model.cx<0 or model.cy<0:raise ValueError("nonnegative principal point required")
    if orientation is not None:
        if not isinstance(orientation,dict) or not {"azimuth_deg","altitude_deg"}<=set(orientation):raise ValueError("explicit orientation or null required")
        orientation=asdict(Orientation(**orientation))
    return dict(camera=asdict(model),orientation=orientation)

def save_model(path,camera,orientation=None):
    obj=make_model(camera,orientation)
    write_json(Path(path),obj)
    return obj

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    for k in ("focal-px","cx","cy"):p.add_argument("--"+k,type=float,required=True)
    p.add_argument("--projection",choices=("pinhole","equidistant"),default="pinhole")
    p.add_argument("--max-theta-deg",type=float,required=True)
    for k in ("k1","k2","p1","p2"):p.add_argument("--"+k,type=float,default=0)
    a=p.parse_args()
    try:save_model(a.output,{k:getattr(a,k) for k in ("focal_px","cx","cy","projection","max_theta_deg","k1","k2","p1","p2")})
    except (OSError,ValueError,TypeError) as e:p.exit(1,f"Model creation failed: {e}\n")
if __name__=="__main__":main()
