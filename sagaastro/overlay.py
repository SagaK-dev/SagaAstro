"""Offline diagnostic overlay. Predicted, detected and associated remain separate."""
from math import isfinite
from pathlib import Path

def render_overlay(image,report):
    import cv2,numpy as np
    if image.dtype!=np.uint8 or image.ndim not in (2,3):
        raise ValueError("expected uint8 image")
    if image.ndim==2:
        out=cv2.cvtColor(image,cv2.COLOR_GRAY2BGR)
    elif image.shape[2]==3:
        out=image.copy()
    else: raise ValueError("expected grayscale or BGR")
    h,w=out.shape[:2]
    if not h or not w or h*w>16_000_000: raise ValueError("invalid image size")
    def xy(row):
        x,y=row["x"],row["y"]
        if not isfinite(x) or not isfinite(y) or not 0<=x<w or not 0<=y<h:
            raise ValueError("overlay position outside image")
        return min(w-1,round(x)),min(h-1,round(y))
    points=report["point_sources"];pred=report["predicted_points"]
    for p in pred:
        cv2.circle(out,xy(p),7,(255,180,0),1)
    for s in points:
        x,y=xy(s)
        cv2.drawMarker(out,(x,y),(0,255,255),cv2.MARKER_CROSS,7,1)
    for row in report["association"]["matches"]:
        si,pi=row["source_index"],row["prediction_index"]
        if type(si) is not int or type(pi) is not int or not 0<=si<len(points) or not 0<=pi<len(pred):
            raise ValueError("overlay association index outside range")
        s,p=xy(points[si]),xy(pred[pi])
        cv2.line(out,s,p,(0,180,0),1)
        # Catalog IDs are tentative, never labelled as confirmed.
        cv2.putText(out,"?"+str(row["catalog_id"])[:24],(s[0]+4,max(12,s[1]-5)),
                    cv2.FONT_HERSHEY_SIMPLEX,.35,(0,255,255),1,cv2.LINE_AA)
    cv2.putText(out,"PREDICTED circles / DETECTED crosses / ? candidate",
                (4,14),cv2.FONT_HERSHEY_SIMPLEX,.32,(255,255,255),1,cv2.LINE_AA)
    cv2.putText(out,"NOT CALIBRATED",(4,28),cv2.FONT_HERSHEY_SIMPLEX,.45,(0,180,255),1,cv2.LINE_AA)
    return out

def save_overlay(path,image,report):
    import cv2
    ok,data=cv2.imencode(".png",render_overlay(image,report))
    if not ok: raise OSError("overlay encoding failed")
    with Path(path).open("xb") as f: f.write(data.tobytes())
