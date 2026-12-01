"""Restricted header-derived celestial coordinates, not independent astrometry."""
from math import isfinite

def inspect_header(header):
    import numpy as np
    from astropy.wcs import WCS
    import warnings
    if not any(key in header for key in ("CTYPE1","CTYPE2")):
        return dict(status="ABSENT")
    # Only undistorted equatorial TAN is accepted in this first slice.
    if (header.get("CTYPE1"),header.get("CTYPE2"))!=("RA---TAN","DEC--TAN"):
        return dict(status="UNSUPPORTED_PROJECTION")
    if any(key not in header for key in ("CRPIX1","CRPIX2","CRVAL1","CRVAL2")):
        return dict(status="INCOMPLETE_WCS")
    if not (all(key in header for key in ("CDELT1","CDELT2")) or all(key in header for key in ("CD1_1","CD1_2","CD2_1","CD2_2"))):
        return dict(status="INCOMPLETE_WCS")
    if any(str(k).startswith(("A_","B_","AP_","BP_","PV","PS","CPDIS","DP","D2IM","DET2IM")) for k in header):
        return dict(status="UNSUPPORTED_DISTORTION")
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            w=WCS(header,fix=False,relax=False)
        if caught or w.pixel_n_dim!=2 or w.world_n_dim!=2 or not w.has_celestial or w.has_distortion:
            return dict(status="UNSUPPORTED_OR_WARNING")
        if not np.isfinite(w.pixel_scale_matrix).all() or abs(np.linalg.det(w.pixel_scale_matrix))<1e-16:
            return dict(status="SINGULAR_TRANSFORM")
        from astropy.wcs.utils import wcs_to_celestial_frame
        frame=wcs_to_celestial_frame(w)
        if frame.name not in ("icrs","fk5","fk4"):
            return dict(status="UNSUPPORTED_FRAME")
        # Serialize only WCS transformation cards, not full observation metadata.
        cards=w.to_header(relax=False)
        # Only coordinate transformation keys, excluding observatory/location/time.
        import re
        allowed=r"(WCSAXES|CTYPE[12]|CRPIX[12]|CRVAL[12]|CUNIT[12]|CDELT[12]|PC[12]_[12]|CD[12]_[12]|RADESYS|EQUINOX|LONPOLE|LATPOLE)"
        return dict(status="HEADER_CELESTIAL_UNVERIFIED",frame=frame.name,
                    header={k:cards[k] for k in cards if re.fullmatch(allowed,k)})
    except (ValueError,TypeError,RuntimeError,KeyError,OverflowError):
        return dict(status="INVALID_WCS")

def annotate(wcs_meta,points,streaks,width,height):
    import numpy as np
    from astropy.wcs import WCS
    from astropy.io.fits import Header
    if wcs_meta["status"]!="HEADER_CELESTIAL_UNVERIFIED":
        return dict(status=wcs_meta["status"],points=[],linear_features=[])
    w=WCS(Header(wcs_meta["header"]),fix=False)
    def transform(p):
        x,y=p
        if not all(isfinite(v) for v in p) or not 0<=x<width or not 0<=y<height:return None
        sky=w.pixel_to_world(x,y).icrs
        # Round-trip checks numerical consistency only.
        xx,yy=w.world_to_pixel(sky)
        ra,dec=float(sky.ra.deg),float(sky.dec.deg)
        err=float(np.hypot(xx-x,yy-y))
        if not all(isfinite(v) for v in (ra,dec,err)) or err>1e-4:return None
        return dict(ra_deg=ra,dec_deg=dec,frame="ICRS",roundtrip_error_px=err,
                    status="HEADER_DERIVED_UNVERIFIED")
    ps=[dict(source_index=i,coordinate=transform(p["source_xy"])) for i,p in enumerate(points)]
    ls=[]
    for i,s in enumerate(streaks):
        ends=[transform(p) for p in s["source_axis_endpoints_xy"]]
        ls.append(dict(source_index=i,endpoints=ends,temporal_order="NOT_ESTABLISHED"))
    return dict(status="HEADER_CELESTIAL_UNVERIFIED",points=ps,linear_features=ls,
                uncertainty=None,independent_validation="NOT_RUN")
