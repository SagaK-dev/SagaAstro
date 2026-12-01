"""Read bounded uncompressed 2-D primary FITS images with explicit scaling."""
from pathlib import Path
from io import BytesIO
from hashlib import sha256
from math import isfinite
from .photo_input import MAX_BYTES,MAX_PIXELS

SUFFIXES={".fit",".fits",".fts"}

def load_fits(path,*,black=None,white=None):
    import numpy as np,astropy,cv2
    from astropy.io import fits
    p=Path(path)
    if p.suffix.lower() not in SUFFIXES or not p.is_file():raise ValueError("unsupported FITS path")
    if type(black) not in (int,float) or type(white) not in (int,float) or not all(isfinite(v) for v in (black,white)) or not black<white or not isfinite(white-black):
        raise ValueError("FITS requires finite explicit black/white physical-value bounds")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES or not raw.startswith(b"SIMPLE  ="):
        raise ValueError("invalid or oversized uncompressed FITS")
    with fits.open(BytesIO(raw),mode="readonly",memmap=False,do_not_scale_image_data=True,
                   lazy_load_hdus=False,ignore_missing_end=False) as hdus:
        if len(hdus)!=1 or not isinstance(hdus[0],fits.PrimaryHDU):
            raise ValueError("only single primary HDU supported")
        h=hdus[0].header
        hdus.verify("exception")
        w,hgt=h.get("NAXIS1"),h.get("NAXIS2")
        bitpix=h.get("BITPIX")
        if h.get("NAXIS")!=2 or type(w) is not int or type(hgt) is not int or w<1 or hgt<1 or w*hgt>MAX_PIXELS or bitpix not in (8,16,32,-32,-64):
            raise ValueError("unsupported FITS image shape or BITPIX")
        if w*hgt*abs(bitpix)//8>len(raw):raise ValueError("FITS data truncated")
        scale,zero=h.get("BSCALE",1),h.get("BZERO",0)
        if not all(type(v) in (int,float) and isfinite(v) for v in (scale,zero)) or scale==0:
            raise ValueError("invalid FITS scaling")
        data=hdus[0].data
        if data is None or data.shape!=(hgt,w):raise ValueError("FITS decoded shape mismatch")
        if "BLANK" in h and bitpix>0 and np.any(data==h["BLANK"]):
            raise ValueError("FITS blank pixels unsupported")
        with np.errstate(over="ignore",invalid="ignore"):
            physical=data.astype(np.float64)*scale+zero
        if not np.isfinite(physical).all():raise ValueError("nonfinite FITS pixels unsupported")
        # Clip before subtracting to avoid overflow for very large finite values.
        image=np.rint((np.clip(physical,black,white)-black)/(white-black)*255).astype(np.uint8)
        def safe(key):
            v=h.get(key)
            if isinstance(v,str):return v[:128]
            if type(v) in (int,float) and isfinite(v):return v
            return None
        from .fits_wcs import inspect_header
        wcs=inspect_header(h)
        meta=dict(source_name=p.name,sha256=sha256(raw).hexdigest(),encoded_bytes=len(raw),
                  format="FITS",mode="PRIMARY_2D",width=w,height=hgt,exif=None,
                  fits_header={k:safe(k) for k in ("DATE-OBS","DATE-END","TIMESYS","EXPTIME","BUNIT","FILTER")},
                  fits_time_status="HEADER_UNVERIFIED",gps_imported=False,
                  conversion=dict(source_bitpix=bitpix,analysis_bits=8,method="FITS_BSCALE_BZERO_EXPLICIT_LINEAR_CLIP",
                                  bscale=scale,bzero=zero,black=black,white=white,
                                  clipped_low=int((physical<black).sum()),clipped_high=int((physical>white).sum())),
                  pixel_frame="FITS_ARRAY_ROW_ZERO_UNFLIPPED",wcs_status=wcs["status"],wcs=wcs,
                  astropy=astropy.__version__,opencv=cv2.__version__,photometry="NOT_ESTABLISHED")
    return image,meta
