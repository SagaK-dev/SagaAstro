"""Fit attitude from manually supplied pixel-to-geometric-AltAz correspondences."""
import argparse,json
from pathlib import Path
from dataclasses import asdict
from .optics import IdealCamera
from .alignment import Correspondence,fit_attitude
from .events import write_json

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path,help="new local JSON diagnostic file")
    a=p.parse_args()
    try:
        with a.input.open("rb") as f: data=f.read(1024*1024+1)
        if len(data)>1024*1024: raise ValueError("input exceeds 1 MiB")
        payload=json.loads(data)
        if set(payload)!={"camera","training","holdout"}:
            raise ValueError("expected camera, training and holdout")
        camera=IdealCamera(**payload["camera"])
        result=fit_attitude(camera,[Correspondence(**v) for v in payload["training"]],
                           [Correspondence(**v) for v in payload["holdout"]])
        from hashlib import sha256
        result.update(format_version=1,camera=asdict(camera),input_sha256=sha256(data).hexdigest(),
                      source="CALLER_SUPPLIED_CORRESPONDENCES_UNVERIFIED")
        write_json(a.output,result)
        print(result["diagnostic"])
        return 0 if result["diagnostic"].endswith("PASS") else 1
    except (ValueError,TypeError,KeyError,OSError,ImportError) as e:
        p.exit(1,f"Alignment failed: {e}\n")

if __name__=="__main__": raise SystemExit(main())
