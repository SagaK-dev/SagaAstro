"""Optional prior-guided stellar diagnostics and unordered line geometry."""
from pathlib import Path
from hashlib import sha256
from dataclasses import asdict
from .verify import strict_json
from .plate import diagnose,digest_json
from .distortion import DistortedCamera
from .optics import Orientation,enu_to_horizontal
from .catalog import load_catalog,predict
from .config import validate

def identify(image,meta,snapshot,utc,catalog_path,manifest_path,model_path,*,gaia=False,allow_prediction=False,labels_path=None,bodies=()):
    if meta["pixel_frame"] in ("HEIF_DECODER_RASTER_ORIENTATION_UNVERIFIED","RAW_BINNED_DECODER_RASTER_UNVERIFIED"):
        raise ValueError("decoder raster astrometry disabled until geometry verified")
    cfg=validate(snapshot["config"])
    for key,actual in (("width_px",image.shape[1]),("height_px",image.shape[0])):
        if cfg["camera"][key] is not None and cfg["camera"][key]!=actual:
            raise ValueError("photo dimensions differ from profile")
    site=cfg["site"]
    if any(site[k] is None for k in ("latitude_deg","longitude_deg","elevation_m")):
        raise ValueError("explicit profile site required")
    with Path(model_path).open("rb") as f:raw=f.read(65537)
    if len(raw)>65536:raise ValueError("model exceeds size limit")
    model=strict_json(raw)
    if not isinstance(model,dict) or set(model)!={"camera","orientation"}:raise ValueError("invalid photo model")
    camera=DistortedCamera(**model["camera"]);orientation=Orientation(**model["orientation"])
    if gaia:
        from .gaia import load_gaia
        catalog=load_gaia(catalog_path,manifest_path)
    else:catalog=load_catalog(catalog_path,manifest_path)
    predictions=predict(catalog,utc,site["latitude_deg"],site["longitude_deg"],site["elevation_m"],allow_prediction=allow_prediction)
    r=diagnose(image,camera,orientation,predictions["stars"])
    r.update(camera=asdict(camera),prior_orientation=asdict(orientation),
             prediction_provenance={k:v for k,v in predictions.items() if k!="stars"},
             context=dict(profile_id=snapshot["profile_id"],profile_revision=snapshot["revision"],
                          config_sha256=digest_json(cfg),camera_generation=None,image_sha256=meta["sha256"],
                          model_sha256=sha256(raw).hexdigest(),utc=utc,time_status="CALLER_SUPPLIED_UNVERIFIED",
                          image_shape=list(image.shape),pixel_frame=meta["pixel_frame"]),
             identification_status="NOT_ESTABLISHED",scientific_validity="NOT_ESTABLISHED")
    if labels_path is not None or bodies:
        from .sky_labels import load_labels,display_predictions
        labels=load_labels(labels_path,catalog) if labels_path is not None else None
        solar=None
        if bodies:
            from .ephemeris import solar_system
            solar=solar_system(utc,site['latitude_deg'],site['longitude_deg'],site['elevation_m'],bodies=bodies,allow_prediction=allow_prediction)
        r['named_predictions']=display_predictions(camera,orientation,r,predictions['stars'],solar['bodies'] if solar else [],labels,image.shape[1],image.shape[0])
        r['named_predictions']['solar_system_provenance']={k:v for k,v in solar.items() if k!='bodies'} if solar else None
        r['named_predictions']['catalog_truncated']=predictions['truncated']
    return r
