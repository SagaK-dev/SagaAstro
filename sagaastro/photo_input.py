"""Local single-image input. Coordinates are encoded-raster pixels, not EXIF-rotated."""
from pathlib import Path
from hashlib import sha256
from io import BytesIO
from datetime import datetime
from math import isfinite

SUFFIXES={".jpg":"JPEG",".jpeg":"JPEG",".png":"PNG",".tif":"TIFF",".tiff":"TIFF",".bmp":"BMP",".webp":"WEBP"}
MAX_BYTES=64*1024*1024
MAX_PIXELS=16_000_000

def load_photo(path,*,black=None,white=None,analysis_max_pixels=None,native_large=False):
    if type(native_large) is not bool or (native_large and analysis_max_pixels is not None):raise ValueError('choose native tiled or resized analysis')
    from .photo_scale import validate_limit,resize_analysis,MAX_SOURCE_PIXELS
    validate_limit(analysis_max_pixels)
    p=Path(path)
    from .raw_photo import SUFFIXES as raw_suffixes
    if p.suffix.lower() in raw_suffixes:
        from .raw_photo import load_raw
        if native_large or analysis_max_pixels is not None:raise ValueError("RAW uses its own binned raster; tile/resize unsupported")
        return load_raw(p,black=black,white=white)
    if p.suffix.lower() in (".heic",".heif"):
        from .heif_photo import load_heif
        if native_large or analysis_max_pixels is not None:raise ValueError('explicit resize/tile not supported for HEIF yet')
        return load_heif(p,black=black,white=white)
    if p.suffix.lower() in (".fit",".fits",".fts"):
        from .fits_photo import load_fits
        if native_large or analysis_max_pixels is not None:raise ValueError('explicit resize/tile not supported for FITS yet')
        return load_fits(p,black=black,white=white)
    from PIL import Image
    import PIL,numpy as np,cv2
    if p.suffix.lower() not in SUFFIXES or not p.is_file():
        raise ValueError("unsupported or missing local photo")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:raise ValueError("photo exceeds encoded byte limit")
    with Image.open(BytesIO(raw)) as img:
        if img.format!=SUFFIXES[p.suffix.lower()]:raise ValueError("photo suffix/codec mismatch")
        w,h=img.size
        maximum=MAX_SOURCE_PIXELS if native_large or analysis_max_pixels is not None else MAX_PIXELS
        if not 1<=w*h<=maximum or min(w,h)<1 or max(w,h)>20000:raise ValueError('photo exceeds source dimensions limit')
        if getattr(img,"n_frames",1)!=1:raise ValueError("multi-image/animated input unsupported")
        # Pillow may apply TIFF orientation internally. Refuse nonidentity
        # TIFF orientation rather than misreport optical coordinate geometry.
        exif=img.getexif()
        orientation=exif.get(274)
        if orientation is not None and (type(orientation) is not int or not 1<=orientation<=8):
            raise ValueError("invalid EXIF orientation")
        if img.format=="TIFF" and orientation not in (None,1):raise ValueError("rotated TIFF unsupported")
        # Whitelist only exposure/time/lens fields; never copy GPS or serial.
        exif_ifd=exif.get_ifd(34665)
        def val(tag):
            v=exif_ifd.get(tag,exif.get(tag))
            if isinstance(v,str):return v[:128]
            if v is not None:
                try:
                    n=float(v)
                    if isfinite(n):return n
                except (TypeError,ValueError,OverflowError,ZeroDivisionError):pass
            return None
        metadata=dict(datetime_original=val(36867),offset_time_original=val(36881),
                      exposure_seconds=val(33434),f_number=val(33437),iso=val(34855),
                      focal_length_mm=val(37386),focal_length_35mm=val(41989),orientation=orientation,
                      time_status="EXIF_UNVERIFIED",gps_imported=False)
        # RGB high-bit-depth PNG/TIFF can be silently reduced by Pillow.
        # Refuse those rather than label the decoded data as native 8-bit.
        if img.format=="PNG":
            bits=raw[24]
            if bits not in (8,16) or (bits==16 and raw[25]!=0):
                raise ValueError("only 8-bit grayscale/RGB or 16-bit grayscale PNG supported")
        if img.format=="TIFF":
            bits=img.tag_v2.get(258,(1,))
            bits=(bits,) if isinstance(bits,int) else tuple(bits)
            if bits not in ((8,),(8,8,8),(16,)):
                raise ValueError("unsupported TIFF bit depth")
        mode=img.mode
        if w*h>MAX_PIXELS and mode not in ("RGB","L"):
            raise ValueError("large photo support is limited to 8-bit RGB/grayscale")
        if mode in ("RGB","L"):
            if black is not None or white is not None:raise ValueError("stretch bounds only for 16-bit grayscale")
            a=np.asarray(img)
            image=cv2.cvtColor(a,cv2.COLOR_RGB2BGR) if mode=="RGB" else a.copy()
            conversion=dict(source_bits=8,analysis_bits=8,method="IDENTITY_OR_RGB_TO_BGR")
        elif mode in ("I;16","I;16L","I;16B","I;16N","I") and img.format in ("PNG","TIFF"):
            if mode=="I" and img.format!="PNG":raise ValueError("32-bit TIFF unsupported")
            a=np.asarray(img)
            if a.ndim!=2 or int(a.min())<0 or int(a.max())>65535:raise ValueError("expected unsigned 16-bit grayscale")
            if (black is None)!=(white is None):raise ValueError("supply both stretch bounds")
            lo,hi=(0.,65535.) if black is None else (black,white)
            if not all(type(v) in (int,float) and isfinite(v) for v in (lo,hi)) or not 0<=lo<hi<=65535:
                raise ValueError("invalid 16-bit stretch")
            image=np.rint(np.clip((a.astype(np.float32)-lo)*(255/(hi-lo)),0,255)).astype(np.uint8)
            conversion=dict(source_bits=16,analysis_bits=8,method="EXPLICIT_LINEAR_CLIP",black=lo,white=hi,
                            clipped_low=int((a<lo).sum()),clipped_high=int((a>hi).sum()))
        else:raise ValueError("unsupported photo mode; use RGB or grayscale without alpha")
        if image.shape[:2]!=(h,w):raise ValueError("decoded raster geometry changed")
        meta=dict(source_name=p.name,sha256=sha256(raw).hexdigest(),encoded_bytes=len(raw),
                  format=img.format,mode=mode,width=w,height=h,exif=metadata,conversion=conversion,
                  pixel_frame="ENCODED_RASTER_UNROTATED",pillow=PIL.__version__,opencv=cv2.__version__,
                  color_management="NOT_MODELED",photometry="NOT_ESTABLISHED")
    image,geometry=resize_analysis(image,analysis_max_pixels)
    meta["analysis_geometry"]=geometry
    return image,meta

def explicit_utc(value):
    if value is None:return None
    from datetime import timezone
    t=datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None or t.utcoffset() is None:raise ValueError("explicit UTC offset required")
    return t.astimezone(timezone.utc).isoformat()
