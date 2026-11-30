"""Optional HEIC/HEIF pixel-only input. Decoder geometry is not calibrated."""
from pathlib import Path
from io import BytesIO
from hashlib import sha256
from .photo_input import MAX_BYTES,MAX_PIXELS

def load_heif(path,*,black=None,white=None):
    if black is not None or white is not None:raise ValueError("HEIF uses decoder 8-bit conversion; stretch unsupported")
    import numpy as np,cv2
    try:import pillow_heif
    except ImportError as e:raise ImportError("HEIC requires optional sagaastro[heif] dependencies") from e
    p=Path(path)
    if not p.is_file():raise ValueError("missing HEIF file")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:raise ValueError("HEIF exceeds encoded size limit")
    mime=pillow_heif.get_file_mimetype(BytesIO(raw))
    if mime not in ("image/heic","image/heif"):raise ValueError("unsupported HEIF container")
    try:
        container=pillow_heif.open_heif(BytesIO(raw),convert_hdr_to_8bit=True,bgr_mode=True)
        if len(container)!=1:raise ValueError("multiple primary images unsupported")
        frame=container[0];w,h=frame.size
        if not 1<=w*h<=MAX_PIXELS or frame.mode not in ("BGR","RGB","L"):
            raise ValueError("unsupported HEIF shape or mode")
        a=np.asarray(frame)
        if a.dtype!=np.uint8 or a.shape not in ((h,w),(h,w,3)):raise ValueError("unsupported HEIF decoded raster")
        image=cv2.cvtColor(a,cv2.COLOR_RGB2BGR) if frame.mode=="RGB" else a.copy()
    except (EOFError,SyntaxError,RuntimeError) as e:raise ValueError("HEIF decode failed") from e
    return image,dict(source_name=p.name,sha256=sha256(raw).hexdigest(),encoded_bytes=len(raw),format="HEIF",
                      mode=frame.mode,width=w,height=h,exif=None,gps_imported=False,
                      conversion=dict(analysis_bits=8,source_bits=None,method="DECODER_8BIT_HDR_CONVERSION_ENABLED"),
                      pixel_frame="HEIF_DECODER_RASTER_ORIENTATION_UNVERIFIED",pillow_heif=pillow_heif.__version__,
                      opencv=cv2.__version__,photometry="NOT_ESTABLISHED",color_management="NOT_MODELED",
                      geometry_status="PIXEL_ONLY_NO_ASTROMETRY")
