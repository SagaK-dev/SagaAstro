"""Sparse native-grid 8-connected components across tile seams.

Core masks are disjoint. No invented pixels or bridging gaps. Local thresholds
can differ; this is a diagnostic, not equivalence to whole-image extraction.
"""
from math import isfinite

def stitch_lines(image,*,tile_size=1024,halo=128,min_delta=12.,max_results=1000,foreground_limit=300000):
    import numpy as np,cv2
    if image.dtype!=np.uint8 or image.ndim not in (2,3) or (image.ndim==3 and image.shape[2]!=3):
        raise ValueError("expected uint8 gray/BGR")
    h,w=image.shape[:2]
    if not 1<=w*h<=48_000_000 or not 256<=tile_size<=2048 or not 32<=halo<=512 or halo>tile_size//2 or type(tile_size) is not int or type(halo) is not int:
        raise ValueError("invalid raster or tile geometry")
    if not isfinite(min_delta) or min_delta<=0 or type(max_results) is not int or not 1<=max_results<=1000 or type(foreground_limit) is not int or not 1<=foreground_limit<=300000:
        raise ValueError("invalid stitch bounds")
    if ((w+tile_size-1)//tile_size)*((h+tile_size-1)//tile_size)>1024:raise ValueError("too many tiles")
    foreground=set();records=[]
    def unresolved(reason):
        return [],dict(status=reason,foreground_pixels=len(foreground),tiles=records,
                       foreground_limit=foreground_limit,foreground_count_complete=False,completeness="NOT_ESTABLISHED",truncated=True)
    for y in range(0,h,tile_size):
        for x in range(0,w,tile_size):
            x1=min(w,x+tile_size);y1=min(h,y+tile_size)
            l=max(0,x-halo);t=max(0,y-halo);r=min(w,x1+halo);b=min(h,y1+halo)
            patch=image[t:b,l:r]
            gray=cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY) if patch.ndim==3 else patch
            residual=gray.astype(np.float32)-cv2.medianBlur(gray,15).astype(np.float32)
            med=float(np.median(residual));mad=float(np.median(np.abs(residual-med)))
            threshold=max(min_delta,med+6*1.4826*mad)
            mask=residual>=threshold
            core=mask[y-t:y1-t,x-l:x1-l]
            n=int(core.sum())
            records.append(dict(core=[x,y,x1,y1],threshold_adu=threshold,foreground_pixels=n))
            if float(mask.mean())>.2:return unresolved("GLOBAL_FOREGROUND_UNRESOLVED")
            if len(foreground)+n>foreground_limit:return unresolved("FOREGROUND_LIMIT_UNRESOLVED")
            yy,xx=np.nonzero(core)
            foreground.update(((yy.astype(np.int64)+y)*w+xx+x).tolist())
    total=len(foreground);candidates=[];components=0;edge_rejected=0;large_rejected=0
    while foreground:
        seed=foreground.pop();pending=[seed];coords=[];area=0
        while pending:
            p=pending.pop();y,x=divmod(p,w);area+=1
            if len(coords)<100001:coords.append((x,y))
            for yy in range(max(0,y-1),min(h,y+2)):
                for xx in range(max(0,x-1),min(w,x+2)):
                    q=yy*w+xx
                    if q in foreground:foreground.remove(q);pending.append(q)
        components+=1
        if area>100000:large_rejected+=1;continue
        if area<8:continue
        pts=np.asarray(sorted(coords),dtype=float)
        if np.any(pts.min(axis=0)==0) or pts[:,0].max()==w-1 or pts[:,1].max()==h-1:
            edge_rejected+=1;continue
        center=pts.mean(axis=0);z=pts-center
        eig,axes=np.linalg.eigh(z.T@z/area)
        if eig[-1]<=0:continue
        major=axes[:,-1];along=z@major;across=z@axes[:,0]
        length=float(np.ptp(along));width=float(np.ptp(across));linearity=1-float(max(0,eig[0])/eig[-1])
        if length<15 or width>8 or linearity<.9:continue
        ends=sorted([list(map(float,center+major*v)) for v in (along.min(),along.max())])
        tiles_crossed=len({(int(x)//tile_size,int(y)//tile_size) for x,y in coords})
        candidates.append(dict(center_xy=center.tolist(),axis_endpoints_xy=ends,length_px=length,width_px=width,
            linearity=linearity,area_px=area,edge_touching=False,core_tiles_crossed=tiles_crossed,
            classification="UNKNOWN_LINEAR_FEATURE",temporal_order="NOT_ESTABLISHED",speed=None,meteor_membership="NOT_ESTABLISHED"))
    candidates.sort(key=lambda q:(-q["length_px"],*q["center_xy"]))
    return candidates[:max_results],dict(status="STITCHED_LINEAR_FEATURE_CANDIDATES",foreground_pixels=total,
        foreground_limit=foreground_limit,foreground_count_complete=True,components=components,edge_rejected=edge_rejected,large_rejected=large_rejected,
        tiles=records,truncated=len(candidates)>max_results or large_rejected>0,
        connectivity="EXACT_8_CONNECTED_CORE_MASKS_NO_GAP_BRIDGING",completeness="NOT_ESTABLISHED")
