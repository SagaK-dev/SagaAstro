"""Exact median/MAD for decoded uint8 frame differences.

No approximate sampling; supports even history and even image sizes.
"""
def background(history,cv,np):
    n=len(history)
    if n in (3,5):
        a=list(history)
        network=((0,1),(1,2),(0,1)) if n==3 else ((0,1),(3,4),(2,4),(2,3),(1,4),(0,3),(0,2),(1,3),(1,2))
        for i,j in network:
            a[i],a[j]=cv.min(a[i],a[j]),cv.max(a[i],a[j])
        return a[n//2].astype(np.float32)
    stack=np.stack(history,axis=-1)
    mid=n//2
    if n%2:
        stack.partition(mid,axis=-1)
        return stack[...,mid].astype(np.float32)
    stack.partition((mid-1,mid),axis=-1)
    return (stack[...,mid-1].astype(np.float32)+stack[...,mid].astype(np.float32))*.5

def median_mad(difference,cv,np):
    # Difference of uint8 values and their temporal median lies exactly on
    # half-integer lattice [-255,255]. Histogram bin centers are integers
    # after doubling; cv float32 counts are exact up to 2**24 pixels.
    doubled=difference*2
    if doubled.size<=2**24:
        counts=cv.calcHist([doubled],[0],None,[1021],[-510.5,510.5]).ravel().astype(np.int64)
    else:
        counts=np.bincount((doubled.astype(np.int16)+510).ravel(),minlength=1021)
    if int(counts.sum())!=difference.size:
        raise RuntimeError("difference histogram count mismatch")
    values=np.arange(-510,511,dtype=np.int64)
    def weighted(values,counts):
        cumulative=np.cumsum(counts,dtype=np.int64)
        n=int(cumulative[-1])
        low=int(np.searchsorted(cumulative,(n-1)//2+1))
        high=int(np.searchsorted(cumulative,n//2+1))
        return (int(values[low])+int(values[high]))/2
    med2=weighted(values,counts)
    deviations=np.abs(values*2-int(med2*2))
    order=np.argsort(deviations)
    mad4=weighted(deviations[order],counts[order])
    return med2/2,mad4/4
