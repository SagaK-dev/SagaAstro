"""Explicit local camera or recorded-video input. No URL input interface."""
from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from time import monotonic_ns
from typing import Any

@dataclass(frozen=True)
class Frame:
    index: int
    image: Any
    arrival_utc: str
    arrival_monotonic_ns: int
    media_position_ms: float | None
    exposure_utc: None = None
    timing_status: str = "NOT_ESTABLISHED"
    generation: int = 0
    source_frame_index: int | None = None
    presentation_timestamp: dict | None = None

def _cv2():
    try:
        import cv2
    except ImportError as error:
        raise RuntimeError("Install requirements-video.txt to use video features") from error
    return cv2

class LocalCapture:
    def __init__(self, source, *, cv=None):
        if type(source) is int:
            if not 0 <= source <= 63:
                raise ValueError("camera index must be 0–63")
            self.kind = "camera"
        else:
            from .video_input import video_path
            path = video_path(source)
            source = str(path)
            self.kind = "recorded"
        self.cv = cv if cv is not None else _cv2()
        self.handle = self.cv.VideoCapture(source)
        self.index = 0
        self.closed = False
        if not self.handle.isOpened():
            self.close()
            raise OSError("capture could not be opened")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        if not self.closed:
            self.closed = True
            self.handle.release()

    def reported_properties(self):
        def number(key):
            value = float(self.handle.get(key))
            return value if isfinite(value) and value > 0 else None
        result = {
            "width_px": number(self.cv.CAP_PROP_FRAME_WIDTH),
            "height_px": number(self.cv.CAP_PROP_FRAME_HEIGHT),
            "fps": number(self.cv.CAP_PROP_FPS),
            "source": "BACKEND_REPORTED_UNVERIFIED",
        }
        if self.kind=="recorded":
            count=number(self.cv.CAP_PROP_FRAME_COUNT)
            result["frame_count"]=int(count) if count is not None and count.is_integer() else None
            result["nominal_duration_s"]=count/result["fps"] if count is not None and result["fps"] else None
        return result

    def read(self):
        if self.closed:
            raise RuntimeError("capture already closed")
        ok, image = self.handle.read()
        arrival = datetime.now(timezone.utc).isoformat()
        monotonic = monotonic_ns()
        if not ok or image is None:
            if self.kind == "camera":
                raise OSError("camera read failed; disconnect or frame loss possible")
            return None  # backend cannot distinguish EOF from decode failure here
        media = None
        if self.kind == "recorded":
            value = float(self.handle.get(self.cv.CAP_PROP_POS_MSEC))
            if isfinite(value) and value >= 0:
                media = value
        result = Frame(self.index, image, arrival, monotonic, media,source_frame_index=self.index if self.kind=="recorded" else None)
        self.index += 1
        return result

def probe_cameras(indices, *, cv=None):
    """Explicitly requested probe, not an exhaustive OS device enumeration."""
    indices = list(indices)
    if len(indices) > 16 or any(type(i) is not int or not 0 <= i <= 63 for i in indices):
        raise ValueError("probe at most 16 valid local camera indices")
    results = []
    for index in dict.fromkeys(indices):
        try:
            with LocalCapture(index,cv=cv) as capture:
                frame = capture.read()
                results.append(dict(index=index,status="FRAME_READ",
                                    properties=capture.reported_properties(),
                                    shape=list(frame.image.shape)))
        except OSError:
            results.append(dict(index=index,status="NOT_READABLE"))
    return results
