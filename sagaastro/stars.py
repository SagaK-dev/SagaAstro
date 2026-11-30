"""Experimental point-source extraction; no stellar identity or calibrated photometry."""
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class PointSource:
    x:float
    y:float
    area_px:int
    flux_adu:float
    peak_adu:float
    width_px:float
    ellipticity:float
    saturated:bool
    centroid_uncertainty_px:None=None

def extract_sources(image,*,min_delta=8.,sigma=6.,min_area=3,max_area=150,
                    max_ellipticity=.65,max_sources=200):
    import cv2
    import numpy as np
    if image.dtype!=np.uint8 or image.ndim not in (2,3):
        raise ValueError("expected decoded uint8 grayscale/BGR")
    if image.ndim==3:
        if image.shape[2]!=3: raise ValueError("expected BGR")
        # A saturated individual color channel is also flagged.
        saturation=image.max(axis=2)==255
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    else:
        gray=image
        saturation=image==255
    if not gray.size or gray.size>16_000_000: raise ValueError("image outside size limit")
    if any(not isfinite(v) or v<=0 for v in (min_delta,sigma)) or not 0<=max_ellipticity<1:
        raise ValueError("invalid extraction threshold")
    if any(type(v) is not int for v in (min_area,max_area,max_sources)) or not 1<=min_area<=max_area<=10000 or not 1<=max_sources<=1000:
        raise ValueError("invalid source limits")
    bg=cv2.medianBlur(gray,15)
    residual=gray.astype(np.float32)-bg.astype(np.float32)
    median=float(np.median(residual))
    mad=float(np.median(np.abs(residual-median)))
    threshold=max(min_delta,median+sigma*1.4826*mad)
    mask=(residual>=threshold).astype(np.uint8)
    if float(mask.mean())>.2:
        return dict(status="GLOBAL_FOREGROUND_UNRESOLVED",sources=[],threshold_adu=threshold,
                    rejected=0,truncated=False)
    count,labels,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    if count>50000:
        return dict(status="COMPONENT_LIMIT_UNRESOLVED",sources=[],threshold_adu=threshold,rejected=0,truncated=False)
    sources=[]; rejected=0
    for i in range(1,count):
        x,y,w,h,area=map(int,stats[i])
        if not min_area<=area<=max_area or x==0 or y==0 or x+w==gray.shape[1] or y+h==gray.shape[0]:
            rejected+=1; continue
        local=labels[y:y+h,x:x+w]==i
        yy,xx=np.nonzero(local)
        flux=residual[y:y+h,x:x+w][local].astype(float)
        total=float(flux.sum())
        if total<=0: rejected+=1; continue
        cx=float(np.dot(xx,flux)/total); cy=float(np.dot(yy,flux)/total)
        centered=np.column_stack((xx-cx,yy-cy))
        cov=(centered.T*flux)@centered/total
        eig=np.linalg.eigvalsh(cov)
        if eig[-1]<=0: rejected+=1; continue
        ell=1-float(np.sqrt(max(0,eig[0])/eig[-1]))
        if ell>max_ellipticity: rejected+=1; continue
        sources.append(PointSource(x+cx,y+cy,area,total,float(flux.max()),
                       float(np.sqrt(max(0,eig.sum()))),ell,bool(saturation[y:y+h,x:x+w][local].any())))
    sources.sort(key=lambda p:(-p.flux_adu,p.y,p.x))
    return dict(status="POINT_SOURCE_CANDIDATES",sources=sources[:max_sources],
                threshold_adu=threshold,rejected=rejected,truncated=len(sources)>max_sources)
