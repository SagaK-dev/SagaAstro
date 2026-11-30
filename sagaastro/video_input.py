"""Local recorded video metadata and explicit decoded-frame ranges."""
from pathlib import Path

VIDEO_SUFFIXES=frozenset((".mp4",".avi",".mov",".mkv",".webm",".m4v",".mts",".m2ts",".mpg",".mpeg",".wmv",".mxf",".3gp"))

def video_path(source):
    p=Path(source).expanduser().resolve(strict=True)
    if not p.is_file() or p.suffix.lower() not in VIDEO_SUFFIXES:
        raise ValueError("select a supported local video file")
    return p

def frame_range(start=0,end=None):
    if type(start) is not int or start<0 or (end is not None and (type(end) is not int or end<=start)):
        raise ValueError("frame range must be zero-based [start,end), with end > start")
    return start,end

def inspect_video(source):
    from .capture import LocalCapture
    path=video_path(source)
    with LocalCapture(path) as capture:
        properties=capture.reported_properties()
        frame=capture.read()
        if frame is None:raise ValueError("no decodable first frame")
        return dict(format_version=1,name=path.name,file_bytes=path.stat().st_size,
            properties=properties,first_decoded_shape=list(frame.image.shape),
            first_media_position_ms=frame.media_position_ms,
            status="FIRST_FRAME_DECODED",full_decode_status="NOT_RUN",
            capture_time_utc=None,timing_status="NOT_ESTABLISHED")

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    a=p.parse_args()
    try:print(json.dumps(inspect_video(a.video),indent=2,allow_nan=False))
    except (OSError,ValueError,RuntimeError) as e:p.exit(1,f"Video inspection failed: {e}\n")

if __name__=="__main__":main()
