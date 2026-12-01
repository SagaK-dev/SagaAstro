"""Explicit user review annotations; never overwrite detection or calibration."""
from pathlib import Path
from hashlib import sha256
from uuid import uuid4
from .verify import _regular,_json
from .events import write_json
from .config import utc_now

LABELS=("METEOR_CANDIDATE","FIREBALL_CANDIDATE","AIRCRAFT_CANDIDATE",
        "SATELLITE_CANDIDATE","INSECT_CANDIDATE","NOISE","UNKNOWN")

def create_review(diagnostic_path,output,*,label,reviewer,notes=""):
    if label not in LABELS: raise ValueError("unknown review label")
    if not isinstance(reviewer,str) or not 1<=len(reviewer.strip())<=128:
        raise ValueError("reviewer identifier required")
    if not isinstance(notes,str) or len(notes)>8192: raise ValueError("invalid review notes")
    path=_regular(Path(diagnostic_path))
    with path.open("rb") as f: raw=f.read(32*1024*1024+1)
    if len(raw)>32*1024*1024: raise ValueError("diagnostic too large")
    import json
    report=json.loads(raw)
    if not isinstance(report,dict) or report.get("format_version")!=1 or type(report.get("track_id")) is not int or report["track_id"]<1 or report.get("model_status")!="CALLER_SUPPLIED_FIXED_ASSUMPTION_NOT_CALIBRATED":
        raise ValueError("expected track diagnostic")
    result=dict(format_version=1,review_id=str(uuid4()),created_utc=utc_now(),
                track_id=report["track_id"],diagnostic_sha256=sha256(raw).hexdigest(),
                label=label,reviewer=reviewer.strip(),notes=notes,source="USER_REVIEW_UNVERIFIED",
                original_detection_unchanged=True,scientific_confirmation="NOT_ESTABLISHED",
                shower_membership="NOT_ESTABLISHED")
    write_json(output,result)
    return result

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("diagnostic",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--label",choices=LABELS,required=True)
    p.add_argument("--reviewer",required=True)
    p.add_argument("--notes",default="")
    a=p.parse_args()
    try: create_review(a.diagnostic,a.output,label=a.label,reviewer=a.reviewer,notes=a.notes)
    except (OSError,ValueError,TypeError,KeyError) as e: p.exit(1,f"Review failed: {e}\n")

if __name__=="__main__": main()
