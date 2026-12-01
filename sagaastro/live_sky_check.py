"""Preflight a fixed sky configuration with an explicit hypothetical time.

No camera is opened and no observation/session is created.
"""
from pathlib import Path
from .live_sky import load_live_sky,HOST,PTS
from .astronomy import _utc
from .video_pts import exact_time
from .observe import profile_snapshot

def check_config(path,snapshot,*,camera=False,utc=None,stamp=None):
    if type(camera) is not bool:raise ValueError("invalid source kind")
    if camera:
        if utc is None or stamp is not None:raise ValueError("camera preflight requires explicit hypothetical UTC")
        row=dict(generation=0,arrival_utc=_utc(utc).isoformat())
    else:
        if utc is not None:raise ValueError("recorded preflight uses configuration anchor and explicit PTS")
        if stamp is None:stamp=dict(pts=0,time_base_num=1,time_base_den=1)
        exact_time(stamp)
        row=dict(generation=0,presentation_timestamp=stamp)
    sky=load_live_sky(path,snapshot,live=camera,decoder="opencv" if camera else "pyav")
    display,result=sky.for_frame(row,(sky.h,sky.w,3))
    return dict(format_version=1,status=result["status"],scope="HYPOTHETICAL_TIME_NO_CAMERA_OR_SESSION",
        context=sky.provenance,prediction=result,
        predicted_count=len(display["stars"])+len(display["solar_system"]) if display is not None else None,
        calibration="NOT_ESTABLISHED",identification="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("configuration",type=Path);p.add_argument("--db",type=Path,required=True)
    p.add_argument("--profile",required=True);p.add_argument("--revision",type=int)
    p.add_argument("--camera",action="store_true",help="hypothetical live camera test")
    p.add_argument("--utc",help="explicit hypothetical host UTC for --camera")
    p.add_argument("--pts",type=int);p.add_argument("--time-base-num",type=int);p.add_argument("--time-base-den",type=int)
    a=p.parse_args()
    try:
        stamp=None
        values=(a.pts,a.time_base_num,a.time_base_den)
        if any(v is not None for v in values):
            if any(v is None for v in values):raise ValueError("PTS requires all three integer fields")
            stamp=dict(pts=a.pts,time_base_num=a.time_base_num,time_base_den=a.time_base_den)
        r=check_config(a.configuration,profile_snapshot(a.db,a.profile,a.revision),camera=a.camera,utc=a.utc,stamp=stamp)
        print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
        return 0 if r["status"]=="PREDICTED_FIXED_PRIOR_NOT_CALIBRATED" else 2
    except (OSError,ValueError,TypeError,KeyError,ImportError) as e:p.exit(1,f"Sky preflight failed: {e}\n")
if __name__=="__main__":raise SystemExit(main())
