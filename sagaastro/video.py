"""Local-only experimental video preview and JSONL pixel-candidate output."""
import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path
from time import monotonic

from .capture import LocalCapture, probe_cameras, _cv2
from .detection import TransientDetector

def replay(source, output=None, preview=False, max_frames=None):
    detector = TransientDetector()
    cv = _cv2()
    # Exclusive creation: never replace a recording or existing analysis.
    handle = None
    frames = candidates = 0
    start = monotonic()
    try:
        with LocalCapture(source,cv=cv) as capture:
            if output is not None:
                handle = Path(output).open("x",encoding="utf-8")
                source_sha = None
                if capture.kind == "recorded":
                    with Path(source).open("rb") as stream:
                        source_sha = hashlib.file_digest(stream,"sha256").hexdigest()
                header = {"type":"header","format_version":1,"source_kind":capture.kind,
                          "source_sha256_at_start":source_sha,
                          "detector":"median-mad-components-v1",
                          "parameters":{"history":5,"min_delta":15.0,"sigma":6.0,
                                        "min_pixels":3,"global_fraction":0.25},
                          "scientific_status":"NOT_ESTABLISHED"}
                handle.write(json.dumps(header,allow_nan=False)+"\n")
            while max_frames is None or frames < max_frames:
                frame = capture.read()
                if frame is None:
                    break
                detection = detector.process(frame.image)
                frames += 1
                candidates += len(detection.blobs)
                if handle:
                    row = {"type":"frame","index":frame.index,
                           "arrival_utc":frame.arrival_utc,
                           "arrival_monotonic_ns":frame.arrival_monotonic_ns,
                           "media_position_ms":frame.media_position_ms,
                           "exposure_utc":None,"timing_status":frame.timing_status,
                           "classification":"NOT_ESTABLISHED",
                           "detection":asdict(detection)}
                    handle.write(json.dumps(row,allow_nan=False)+"\n")
                if preview:
                    display = frame.image.copy()
                    for blob in detection.blobs:
                        cv.circle(display,(round(blob.x),round(blob.y)),8,(0,255,255),1)
                    cv.putText(display,detection.status,(10,24),cv.FONT_HERSHEY_SIMPLEX,
                               0.5,(0,255,255),1,cv.LINE_AA)
                    cv.imshow("SagaAstro experimental pixel candidates (Q to exit)",display)
                    if cv.waitKey(1)&0xff in (ord("q"),27):
                        break
            elapsed = monotonic()-start
            if handle:
                handle.write(json.dumps({"type":"end","frames":frames,
                                         "pixel_components":candidates,
                                         "termination":"LOOP_ENDED_EOF_OR_LIMIT_OR_USER",
                                         "source_integrity_during_run":"NOT_ESTABLISHED"})+"\n")
            return {"frames":frames,"pixel_components":candidates,
                    "host_processing_fps":frames/elapsed if elapsed>0 else None,
                    "dropped_frames":None,"scientific_status":"NOT_ESTABLISHED"}
    finally:
        if handle:
            handle.close()
        if preview:
            cv.destroyAllWindows()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--file",type=Path)
    modes.add_argument("--camera",type=int)
    modes.add_argument("--probe",type=int,nargs="+")
    parser.add_argument("--output",type=Path,help="new JSONL file")
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--max-frames",type=int)
    args = parser.parse_args()
    if args.max_frames is not None and args.max_frames < 1:
        parser.error("--max-frames must be positive")
    if args.probe is not None:
        if args.output or args.preview or args.max_frames is not None:
            parser.error("--probe does not accept replay options")
        print(json.dumps(probe_cameras(args.probe),indent=2))
        return
    if not args.preview and args.output is None:
        parser.error("choose --preview or --output")
    if args.camera is not None and not args.preview and args.max_frames is None:
        parser.error("headless camera acquisition requires --max-frames")
    try:
        source = args.file if args.file is not None else args.camera
        print(json.dumps(replay(source,args.output,args.preview,args.max_frames),indent=2))
    except (OSError,ValueError,RuntimeError) as error:
        parser.exit(1,f"Video error: {error}\n")

if __name__ == "__main__":
    main()
