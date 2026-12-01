"""Diagnostic relative intensity normalization and bounded median/MAD rejection."""
from math import isfinite

def normalize_aligned(reference,aligned,valid,training,holdout):
    import numpy as np
    def flux(image,x,y):
        x,y=round(x),round(y)
        if x<5 or y<5 or x+5>=image.shape[1] or y+5>=image.shape[0]:return None
        a=image[y-5:y+6,x-5:x+6]
        if not valid[y-5:y+6,x-5:x+6].all() or a.max()>=250:return None
        yy,xx=np.indices(a.shape);radius=(xx-5)**2+(yy-5)**2
        bg=float(np.median(a[radius>=16]))
        f=float((a[radius<=9].astype(float)-bg).sum())
        return f if f>30 else None
    def ratios(rows):
        values=[]
        for row in rows:
            x,y=row["reference_xy"]
            r=flux(reference,x,y);m=flux(aligned,x,y)
            if r is not None and m is not None:values.append(r/m)
        return np.asarray(values,float)
    train=ratios(training);held=ratios(holdout)
    if len(train)<4 or len(held)<3:raise ValueError("insufficient unsaturated aperture pairs for normalization")
    gain=float(np.median(train))
    train_error=float(np.median(np.abs(train/gain-1)))
    hold_error=float(np.median(np.abs(held/gain-1)))
    if not .5<=gain<=2 or train_error>.2 or hold_error>.2:
        raise ValueError("relative gain or aperture consistency gate failed")
    # Bounded uniform raster sample; not a source/exposure calibration.
    step=max(1,int(np.ceil(np.sqrt(reference.size/100000))))
    sample=valid[::step,::step]
    if sample.sum()<100:raise ValueError("insufficient overlap background samples")
    offset=float(np.median(reference[::step,::step][sample].astype(float)-gain*aligned[::step,::step][sample]))
    if abs(offset)>64:raise ValueError("relative offset exceeds bound")
    result=aligned.astype(np.float32)*gain+offset
    return result,dict(method="MATCHED_APERTURE_MEDIAN_GAIN_AND_OVERLAP_MEDIAN_OFFSET",
        gain=gain,offset_adu=offset,training_apertures=len(train),holdout_apertures=len(held),
        training_median_relative_error=train_error,holdout_median_relative_error=hold_error,
        background_samples=int(sample.sum()),photometry="NOT_ESTABLISHED")

def robust_mean(images,masks,*,sigma=3.,floor_adu=8.):
    import numpy as np
    if type(sigma) not in (float,int) or not isfinite(sigma) or not 2<=sigma<=8 or not isfinite(floor_adu) or floor_adu<=0:
        raise ValueError("invalid rejection threshold")
    if not 5<=len(images)<=16 or len(images)!=len(masks):raise ValueError("clipping requires 5–16 frames")
    h,w=images[0].shape
    if len(images)*h*w>24_000_000:raise ValueError("robust stack sample limit")
    mean=np.empty((h,w),np.float32);coverage=np.empty((h,w),np.uint16)
    rejected=np.zeros((h,w),np.uint16)
    # Process stripes, avoiding a full temporary N x H x W cube.
    rows=max(1,min(128,500000//(len(images)*w)))
    for y in range(0,h,rows):
        s=slice(y,min(h,y+rows))
        data=np.stack([a[s] for a in images]).astype(np.float32)
        valid=np.stack([m[s] for m in masks])
        counts=valid.sum(axis=0)
        if np.any(counts==0):raise ValueError("no valid sample in reference raster")
        data[~valid]=np.nan
        med=np.nanmedian(data,axis=0)
        mad=np.nanmedian(np.abs(data-med),axis=0)
        limit=np.maximum(floor_adu,sigma*1.4826*mad)
        keep=valid&((counts<5)|(np.abs(data-med)<=limit))
        n=keep.sum(axis=0)
        if np.any(n==0):raise ValueError("all samples rejected")
        mean[s]=np.sum(np.where(keep,data,0),axis=0)/n
        coverage[s]=n
        rejected[s]=counts-n
    return mean,coverage,rejected
