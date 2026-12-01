"""Versioned, nullable configuration. Values are user inputs, not measurements."""
from copy import deepcopy
from datetime import datetime, timezone
from math import isfinite
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCHEMA_VERSION = 1
# field: (type, optional minimum, optional maximum)
FIELDS = {
    "site": {
        "name": (str,), "latitude_deg": (float, -90, 90),
        "longitude_deg": (float, -180, 180), "elevation_m": (float,),
        "timezone": (str,), "environment": (str,), "light_pollution": (str,),
        "obstructions": (str,), "site_count": (int, 1),
    },
    "camera": {
        "device": (str,), "manufacturer": (str,), "model": (str,),
        "sensor_model": (str,), "sensor_width_mm": (float, 0),
        "sensor_height_mm": (float, 0), "pixel_um": (float, 0),
        "lens": (str,), "focal_length_mm": (float, 0), "f_number": (float, 0),
        "horizontal_fov_deg": (float, 0, 360), "vertical_fov_deg": (float, 0, 360),
        "width_px": (int, 1), "height_px": (int, 1), "fps": (float, 0),
        "exposure_ms": (float, 0), "gain_iso": (float, 0),
        "bit_depth": (int, 1, 64), "color_mode": (str,), "connection": (str,),
        "mount": (str,), "cooling": (bool,), "tracking": (bool,),
    },
    "optics": {
        "azimuth_deg": (float, 0, 360), "altitude_deg": (float, -90, 90),
        "roll_deg": (float, -360, 360), "projection": (str,),
        "distortion": (str,), "crop": (str,), "binning": (int, 1),
        "flip_horizontal": (bool,), "flip_vertical": (bool,),
        "moving_mount": (bool,), "mask": (str,),
    },
    "runtime": {
        "backend": (str,), "gpu": (str,), "cpu_limit_pct": (float, 1, 100),
        "memory_limit_mb": (int, 1), "priority": (str,),
        "external_api": (bool,), "network": (bool,), "offline": (bool,),
    },
    "targets": {
        "stars": (bool,), "planets": (bool,), "moon": (bool,),
        "comets": (bool,), "asteroids": (bool,), "clusters": (bool,),
        "nebulae": (bool,), "galaxies": (bool,), "constellations": (bool,),
        "meteors": (bool,), "fireballs": (bool,), "showers": (bool,),
        "satellites": (bool,), "unknown_lights": (bool,), "names_or_ids": (str,),
    },
    "detection": {
        "preset": (str,), "sensitivity": (float, 0, 1),
        "background_threshold": (float, 0), "min_brightness": (float, 0),
        "min_snr": (float, 0), "min_track_px": (float, 0),
        "min_duration_s": (float, 0), "max_duration_s": (float, 0),
        "min_angular_speed_deg_s": (float, 0), "max_angular_speed_deg_s": (float, 0),
        "faint": (bool,), "fireball": (bool,), "short_track": (bool,),
        "fragmentation": (bool,), "aircraft_filter": (bool,),
        "satellite_filter": (bool,), "insect_filter": (bool,),
        "noise_filter": (bool,), "ml_assist": (bool,), "shower_estimation": (bool,),
        "notify": (bool,), "save_unknown": (bool,), "save_false_positive": (bool,),
    },
    "storage": {
        "directory": (str,), "formats": (str,), "max_mb": (int, 1),
        "retention_days": (int, 1), "auto_delete": (bool,), "raw_video": (bool,),
        "processed_video": (bool,), "pre_event_s": (float, 0),
        "post_event_s": (float, 0), "fits": (bool,), "csv_json": (bool,),
        "backup": (bool,), "share": (bool,),
    },
}
CALIBRATION_DEPENDENCIES = ("site", "camera", "optics")
PRESETS = {"standard", "high_sensitivity", "low_false_positive", "fireball", "research", "custom"}
POSITIVE = {"sensor_width_mm", "sensor_height_mm", "pixel_um", "focal_length_mm",
            "f_number", "horizontal_fov_deg", "vertical_fov_deg", "fps", "exposure_ms"}

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def defaults():
    config = {group: dict.fromkeys(fields) for group, fields in FIELDS.items()}
    config["runtime"].update(backend="auto", external_api=False, network=False, offline=True)
    config["storage"].update(auto_delete=False, share=False)
    config["detection"]["preset"] = "standard"
    return config

def validate(config):
    if not isinstance(config, dict) or set(config) != set(FIELDS):
        raise ValueError("unexpected or missing configuration sections")
    result = deepcopy(config)
    for group, fields in FIELDS.items():
        values = result[group]
        if not isinstance(values, dict) or set(values) != set(fields):
            raise ValueError(f"unexpected or missing fields in {group}")
        for key, spec in fields.items():
            value = values[key]
            if value is None:
                continue
            expected = spec[0]
            if expected is float:
                if type(value) not in (int, float):
                    raise ValueError(f"{group}.{key}: expected finite number")
                try:
                    finite = isfinite(value)
                except OverflowError:
                    finite = False
                if not finite:
                    raise ValueError(f"{group}.{key}: expected finite number")
                value = float(value)
                values[key] = value
            elif type(value) is not expected:
                raise ValueError(f"{group}.{key}: expected {expected.__name__}")
            if expected in (int, float):
                if len(spec) > 1 and value < spec[1] or len(spec) > 2 and value > spec[2]:
                    raise ValueError(f"{group}.{key}: outside allowed range")
                if key in POSITIVE and value <= 0:
                    raise ValueError(f"{group}.{key}: must be positive")
            if expected is str and (not value.strip() or len(value) > 8192):
                raise ValueError(f"{group}.{key}: invalid text length")
    tz = result["site"]["timezone"]
    if tz is not None:
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError("unknown IANA timezone; install tzdata if necessary") from error
    if result["optics"]["azimuth_deg"] == 360:
        result["optics"]["azimuth_deg"] = 0.0
    d = result["detection"]
    for low, high in [("min_duration_s", "max_duration_s"),
                      ("min_angular_speed_deg_s", "max_angular_speed_deg_s")]:
        if d[low] is not None and d[high] is not None and d[low] > d[high]:
            raise ValueError(f"{low} must not exceed {high}")
    if d["preset"] is not None and d["preset"] not in PRESETS:
        raise ValueError("unknown detection preset")
    if result["runtime"]["backend"] not in (None, "auto", "cpu", "gpu"):
        raise ValueError("backend must be auto, cpu, or gpu")
    if result["runtime"]["offline"] and (result["runtime"]["network"] or result["runtime"]["external_api"]):
        raise ValueError("offline mode conflicts with network/API access")
    if result["runtime"]["external_api"] and result["runtime"]["network"] is not True:
        raise ValueError("external API requires network permission")
    return result

def calibration_after_edit(old_config, new_config, previous):
    # Conservative M0 invalidation. No path in M0 can create a VALID solution.
    if previous not in {"NOT_CALIBRATED", "CALIBRATING", "VALID", "DEGRADED", "INVALID", "FAILED"}:
        raise ValueError("unknown calibration state")
    if any(old_config[group] != new_config[group] for group in CALIBRATION_DEPENDENCIES):
        return "NOT_CALIBRATED" if previous == "NOT_CALIBRATED" else "INVALID"
    return previous

def readiness(config):
    config = validate(config)
    return {
        "configuration": "VALID",
        "site_coordinates": "ENTERED" if all(config["site"][k] is not None for k in
                                             ("latitude_deg", "longitude_deg")) else "UNKNOWN",
        "camera": "NOT_RUN",
        "time_sync": "NOT_RUN",
        "pixel_analysis": "NOT_IMPLEMENTED",
        "celestial_coordinates": "NOT_ESTABLISHED",
        "catalog_matching": "NOT_IMPLEMENTED",
        "meteor_shower_membership": "NOT_ESTABLISHED",
    }
