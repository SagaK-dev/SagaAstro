"""Optional Bayer RAW pixel-only analysis; no demosaic or calibrated photometry."""
from pathlib import Path
from io import BytesIO
from hashlib import sha256
from math import isfinite

SUFFIXES={".dng",".cr2",".cr3",".nef",".arw",".raf",".orf",".rw2"}
MAX_BYTES=128*1024*1024
MAX_VISIBLE_PIXELS=48_000_000

def bin_bayer(mosaic,pattern,black_levels,white_levels,*,black=0.,white=1.):
    import numpy as np
    if not all(type(v) in (int,float) and isfinite(v) for v in (black,white)) or not 0<=black<white<=1:
        raise ValueError("RAW stretch bounds must be normalized fractions in [0,1]")
    if mosaic.dtype!=np.uint16 or mosaic.ndim!=2 or mosaic.size>MAX_VISIBLE_PIXELS or min(mosaic.shape)<2:
        raise ValueError("unsupported Bayer mosaic dimensions")
    p=np.asarray(pattern)
    if p.shape!=(2,2) or p.dtype.kind not in "iu" or np.any(p<0) or np.any(p>3):
        raise ValueError("only 2x2 Bayer patterns supported")
    if len(black_levels)!=4 or len(white_levels)!=4 or any(not isfinite(v) for v in (*black_levels,*white_levels)):
        raise ValueError("invalid RAW black/white levels")
    h,w=mosaic.shape;h2,w2=h//2,w//2
    result=np.zeros((h2,w2),np.float32)
    for y in range(2):
        for x in range(2):
            c=int(p[y,x]);lo,hi=black_levels[c],white_levels[c]
            if not 0<=lo<hi<=65535:raise ValueError("invalid channel levels")
            v=mosaic[y:2*h2:2,x:2*w2:2].astype(np.float32)
            result+=np.clip((v-lo)/(hi-lo),0,1)*.25
    image=np.rint(np.clip((result-black)/(white-black),0,1)*255).astype(np.uint8)
    return image,dict(method="BAYER_2X2_MEAN_CHANNEL_LEVEL_NORMALIZED",black=black,white=white,
        channel_black_levels=list(black_levels),channel_white_levels=list(white_levels),
        visible_pattern=p.tolist(),visible_width=w,visible_height=h,
        discarded_right=w%2,discarded_bottom=h%2,
        clipped_low=int((result<black).sum()),clipped_high=int((result>white).sum()),
        source_bits=None,analysis_bits=8)

def load_raw(path,*,black=None,white=None):
    try:import rawpy
    except ImportError as e:raise ImportError("install sagaastro[raw] for camera RAW") from e
    import numpy as np
    p=Path(path)
    if p.suffix.lower() not in SUFFIXES or not p.is_file():raise ValueError("unsupported local RAW path")
    if (black is None)!=(white is None):raise ValueError("supply both normalized RAW stretch bounds")
    lo,hi=(0.,1.) if black is None else (black,white)
    if not all(type(v) in (int,float) and isfinite(v) for v in (lo,hi)) or not 0<=lo<hi<=1:raise ValueError("invalid RAW stretch")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:raise ValueError("RAW file exceeds 128 MiB")
    try:
        with rawpy.imread(BytesIO(raw)) as r:
            sz=r.sizes
            if not 1<=sz.raw_height*sz.raw_width<=64_000_000 or not 1<=sz.height*sz.width<=MAX_VISIBLE_PIXELS:
                raise ValueError("RAW dimensions exceed limits")
            if r.raw_pattern is None or r.raw_pattern.shape!=(2,2):raise ValueError("unsupported non-Bayer RAW")
            pattern=np.asarray([[r.raw_color(sz.top_margin+y,sz.left_margin+x) for x in range(2)] for y in range(2)])
            desc=r.color_desc
            if sorted(chr(desc[int(c)]) for c in pattern.ravel())!=["B","G","G","R"]:
                raise ValueError("unsupported color filter array")
            mosaic=r.raw_image_visible
            if mosaic.shape!=(sz.height,sz.width):raise ValueError("RAW visible geometry mismatch")
            black_levels=[int(v) for v in r.black_level_per_channel]
            camera_white=r.camera_white_level_per_channel
            white_levels=[int(v) if v and v>0 else int(r.white_level) for v in (camera_white or [0]*4)]
            image,conversion=bin_bayer(mosaic,pattern,black_levels,white_levels,black=lo,white=hi)
            sensor=dict(raw_width=int(sz.raw_width),raw_height=int(sz.raw_height),
                        visible_top=int(sz.top_margin),visible_left=int(sz.left_margin),
                        decoder_flip=int(sz.flip),rotation_applied=False)
    except rawpy.LibRawError as e:raise ValueError("RAW decoder rejected file: "+str(e)) from e
    h,w=image.shape
    return image,dict(source_name=p.name,sha256=sha256(raw).hexdigest(),encoded_bytes=len(raw),
        format="CAMERA_RAW",mode="BAYER_BINNED_GRAYSCALE",width=w,height=h,exif=None,gps_imported=False,
        conversion=conversion,sensor=sensor,pixel_frame="RAW_BINNED_DECODER_RASTER_UNVERIFIED",
        rawpy=rawpy.__version__,libraw=list(rawpy.libraw_version),
        geometry_status="PIXEL_ONLY_NO_ASTROMETRY",photometry="NOT_ESTABLISHED",
        decoder_scope="FIRST_MAIN_IMAGE_TRUSTED_LOCAL_INPUT")
