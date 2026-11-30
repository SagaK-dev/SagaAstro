"""Explicit offline prediction CLI, independent of observation calibration."""
import argparse,json
from .astronomy import time_quantities,icrs_to_horizontal,horizontal_to_icrs

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--utc",required=True)
    p.add_argument("--longitude",required=True,type=float)
    p.add_argument("--latitude",type=float)
    p.add_argument("--height",type=float)
    g=p.add_mutually_exclusive_group()
    g.add_argument("--icrs",type=float,nargs=2,metavar=("RA_DEG","DEC_DEG"))
    g.add_argument("--horizontal",type=float,nargs=2,metavar=("AZ_DEG","ALT_DEG"))
    a=p.parse_args()
    try:
        result=time_quantities(a.utc,a.longitude)
        if a.icrs is not None or a.horizontal is not None:
            if a.latitude is None or a.height is None: p.error("explicit latitude and height required")
            args=(a.utc,a.latitude,a.longitude,a.height)
            result["direction"]=(icrs_to_horizontal(*a.icrs,*args) if a.icrs is not None
                                  else horizontal_to_icrs(*a.horizontal,*args))
        print(json.dumps(result,indent=2,allow_nan=False))
    except (ImportError,ValueError,OSError) as e:
        p.exit(1,f"Offline sky calculation failed: {e}\n")

if __name__=="__main__": main()
