"""Single-exposure linear bright components; not motion or meteor classification."""
from math import isfinite

def extract_streaks(image,*,min_delta=12.,sigma=6.,min_length=15.,max_width=8.,min_linearity=.9,max_candidates=200):
    import numpy as np,cv2
    if image.dtype!=np.uint8 or image.ndim not in (2,3) or (image.ndim==3 and image.shape[2]!=3) or not 1<=image.shape[0]*image.shape[1]<=16_000_000:
        raise ValueError("expected bounded uint8 grayscale/BGR")
    if any(not isfinite(v) or v<=0 for v in (min_delta,sigma,min_length,max_width)) or not 0<min_linearity<=1 or type(max_candidates) is not int or not 1<=max_candidates<=1000:
        raise ValueError("invalid streak thresholds")
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY) if image.ndim==3 else image
    residual=gray.astype(np.float32)-cv2.medianBlur(gray,15).astype(np.float32)
    med=float(np.median(residual));mad=float(np.median(np.abs(residual-med)))
    threshold=max(min_delta,med+sigma*1.4826*mad)
    mask=(residual>=threshold).astype(np.uint8)
    if mask.mean()>.2:return dict(status="GLOBAL_FOREGROUND_UNRESOLVED",candidates=[],threshold_adu=threshold,truncated=False)
    count,labels,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    # Limit total candidate work; noisy exposures are unresolved rather than silently cropped.
    if count>50000:return dict(status="COMPONENT_LIMIT_UNRESOLVED",candidates=[],threshold_adu=threshold,truncated=False)
    candidates=[]
    for i in range(1,count):
        x,y,w,h,area=map(int,stats[i])
        if area<min_length*.5 or max(w,h)<min_length*.7 or area>100000:continue
        yy,xx=np.nonzero(labels[y:y+h,x:x+w]==i)
        pts=np.column_stack((xx+x,yy+y)).astype(float)
        center=pts.mean(axis=0)
        centered=pts-center
        eig,axes=np.linalg.eigh(centered.T@centered/len(pts))
        if eig[-1]<=0:continue
        major=axes[:,-1];minor=axes[:,0]
        along=centered@major;across=centered@minor
        length=float(np.ptp(along));width=float(np.ptp(across))
        linearity=1-float(max(0,eig[0])/eig[-1])
        if length<min_length or width>max_width or linearity<min_linearity:continue
        ends=sorted([list(map(float,center+major*v)) for v in (along.min(),along.max())])
        candidates.append(dict(center_xy=center.tolist(),axis_endpoints_xy=ends,length_px=length,width_px=width,
                               linearity=linearity,area_px=area,edge_touching=x==0 or y==0 or x+w==gray.shape[1] or y+h==gray.shape[0],
                               classification="UNKNOWN_LINEAR_FEATURE",temporal_order="NOT_ESTABLISHED",
                               speed=None,meteor_membership="NOT_ESTABLISHED"))
    candidates.sort(key=lambda r:(-r["length_px"],*r["center_xy"]))
    return dict(status="LINEAR_FEATURE_CANDIDATES",candidates=candidates[:max_candidates],
                threshold_adu=threshold,truncated=len(candidates)>max_candidates)
