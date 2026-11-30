"""Experimental observation sessions. Explicit local input and output."""
import argparse
import hashlib
import json
from pathlib import Path
from dataclasses import asdict
from time import monotonic,perf_counter
from copy import deepcopy

from . import __version__
from .capture import LocalCapture,_cv2
from .config import defaults,validate,utc_now
from .detection import TransientDetector,DETECTOR_ALGORITHM
from .events import EventRecorder,EvidenceFrame,write_json
from .pipeline import CaptureWorker
from .store import Store
from .tracking import Tracker
from .writer import ArchiveWorker
from .timing import TimingMonitor
from .png import encode_png,validate_compression

def profile_snapshot(db_path,profile_id,revision=None):
    if profile_id is None:
        if revision is not None: raise ValueError('revision requires profile')
        return dict(profile_id=None,revision=None,config=defaults(),source="DEFAULTS_NOT_MEASURED")
    if not db_path or not Path(db_path).is_file():
        raise ValueError("existing profile database required")
    record=Store(db_path).get(profile_id,revision)
    if record["deleted"]: raise ValueError("profile archived")
    return dict(profile_id=profile_id,revision=record["revision"],
                schema_version=record["schema_version"],config=record["config"],
                source="STORED_PROFILE_UNVERIFIED")

def observe(source,directory,*,snapshot=None,preview=False,limit=None,pre=5,post=5,
            queue_capacity=4,session_bytes=512*1024*1024,capture_factory=None,
            reconnect_attempts=0,png_compression=None,archive_policy="eager",ring_bytes=32*1024*1024,
            archive_queue_capacity=2,encode_workers=1,start_frame=0,end_frame=None,progress=False,decoder='opencv',dashboard=False,night_preview=False,sky_config=None):
    if sky_config is not None and not dashboard:raise ValueError('sky configuration requires dashboard')
    if type(dashboard) is not bool or type(night_preview) is not bool or (night_preview and not dashboard):raise ValueError('invalid dashboard settings')
    if dashboard and not progress:raise ValueError('dashboard requires cooperative progress')
    if decoder not in ('opencv','pyav') or (decoder=='pyav' and (type(source) is int or capture_factory is not None)):
        raise ValueError('PyAV decoder requires a real recorded video')
    from .video_pts import capture_for,PresentationMonitor
    if decoder=='pyav':
        try:import av
        except ImportError as e:raise ValueError('install sagaastro[pts] for PyAV decoding') from e
    if type(progress) is not bool:raise ValueError('invalid progress policy')
    from .video_input import frame_range,video_path
    frame_range(start_frame,end_frame)
    if (type(source) is int or capture_factory is not None) and (start_frame or end_frame is not None):
        raise ValueError('frame ranges require a real recorded file')
    validate_compression(png_compression)
    if type(archive_queue_capacity) is not int or not 1<=archive_queue_capacity<=16 or type(encode_workers) is not int or not 1<=encode_workers<=4 or (archive_policy=='eager' and encode_workers!=1):
        raise ValueError('invalid archive queue or encoding policy')
    if type(queue_capacity) is not int or not 1<=queue_capacity<=32:
        raise ValueError('invalid capture queue capacity')
    if archive_policy not in ("eager","deferred") or type(ring_bytes) is not int or not 1<=ring_bytes<=512*1024*1024:
        raise ValueError("invalid archive policy or ring byte limit")
    if limit is not None and (type(limit) is not int or limit<1):
        raise ValueError("frame limit must be positive")
    if type(source) is int and not preview and not dashboard and limit is None:
        raise ValueError("headless camera requires frame limit")
    cv=_cv2()
    import numpy as np
    snapshot=profile_snapshot(None,None) if snapshot is None else deepcopy(snapshot)
    config=validate(snapshot["config"])
    snapshot["config"]=config
    if config["targets"]["meteors"] is False:
        raise ValueError("profile disables meteor candidate analysis")
    if config["storage"]["raw_video"] is False:
        raise ValueError("profile disables unannotated image preservation")
    storage_limit=config["storage"]["max_mb"]
    if storage_limit is not None:
        session_bytes=min(session_bytes,storage_limit*1024*1024)
    delta=config["detection"]["background_threshold"]
    detector=TransientDetector(min_delta=15.0 if delta is None else max(1.0,delta))
    tracker=Tracker()
    live=type(source) is int
    source_hash=None
    if not live and capture_factory is None:
        path=video_path(source)
        with path.open("rb") as f:
            source_hash=hashlib.file_digest(f,"sha256").hexdigest()
        source=path
    sky=None
    if sky_config is not None:
        from .live_sky import load_live_sky
        sky=load_live_sky(sky_config,snapshot,live=live,decoder=decoder)
    root=Path(directory)
    root.mkdir(parents=True,exist_ok=False)
    def encode(image):
        return encode_png(image,png_compression)
    if archive_policy=="deferred":
        from .deferred_archive import DeferredRecorder
        recorder=DeferredRecorder(root/"events",encoder=encode,pre=pre,post=post,ring_bytes=ring_bytes,session_bytes=session_bytes,encode_workers=encode_workers)
    else:
        recorder=EventRecorder(root/"events",pre=pre,post=post,ring_bytes=ring_bytes,session_bytes=session_bytes)
    recorded=not live and capture_factory is None
    requested_count=end_frame-start_frame if end_frame is not None else None
    if recorded and limit is not None:requested_count=min(requested_count,limit) if requested_count is not None else limit
    worker=CaptureWorker(capture_factory or (lambda:capture_for(source,decoder)),
                         capacity=queue_capacity,live=live,reconnect_attempts=reconnect_attempts,readonly_frames=True,skip_frames=start_frame,read_limit=requested_count if recorded else None,inspect_properties=recorded)
    archive=ArchiveWorker(recorder,encode,capacity=archive_queue_capacity)
    from .progress import ProgressControl
    control=ProgressControl(root,progress)
    timing=TimingMonitor()
    pts_monitor=PresentationMonitor() if decoder=="pyav" else None
    write_json(root/"session.json",dict(format_version=1,created_utc=utc_now(),
        software_version=__version__,git_sha=None,opencv=cv.__version__,numpy=np.__version__,
        source_kind="injected_test_source" if capture_factory else ("camera" if live else "recorded"),
        source_sha256_at_start=source_hash,recorded_input=(dict(name=source.name,start_frame=start_frame,end_frame_exclusive=end_frame,max_frames=limit,range_method="SEQUENTIAL_DECODE_NO_SEEK",decoder=decoder) if recorded else None),source_integrity_during_run="NOT_ESTABLISHED",
        profile_snapshot=snapshot,applied_profile_fields=["detection.background_threshold",
        "targets.meteors","storage.raw_video","storage.max_mb"],
        effective_parameters=dict(detector_algorithm=DETECTOR_ALGORITHM,history=5,min_delta=detector.min_delta,sigma=6,
            min_pixels=3,global_fraction=.25,max_step_px=40,max_gap=2,
            pre_frames=pre,post_frames=post,queue_capacity=queue_capacity,session_png_bytes_limit=session_bytes,
            reconnect_attempts=reconnect_attempts,archive_queue_capacity=archive_queue_capacity,encode_workers=encode_workers,png_compression=png_compression,
            archive_policy=archive_policy,ring_bytes=ring_bytes,archive_image_ownership='CAPTURE_OWNED_READONLY_V1',ring_storage="DECODED_PIXELS" if archive_policy=="deferred" else "PNG"),
        dashboard_preview=dict(enabled=dashboard,night=night_preview,diagnostic_only=True,sky=sky.provenance if sky is not None else None),
        scientific_status="NOT_ESTABLISHED",archive_kind="DECODED_UNANNOTATED_PNG_NOT_SENSOR_RAW"))
    count=components=0
    def publish(state='RUNNING',force=False):
        expected=requested_count if recorded else limit
        basis='REQUESTED_FRAME_COUNT' if expected is not None else 'UNKNOWN'
        if expected is None and recorded and worker.source_properties:
            total=worker.source_properties.get('frame_count')
            if total is not None:expected=max(0,total-start_frame);basis='BACKEND_REPORTED_UNVERIFIED'
        control.publish(state=state,processed=count,skipped=worker.skipped_frames,expected=expected,expected_basis=basis,force=force)
    def on_idle():
        publish()
        return control.stop_requested()
    if progress:worker.idle_callback=on_idle
    publish(force=True)
    detector_seconds=tracking_seconds=log_seconds=0.
    previous=previous_shape=previous_generation=None
    reason="ERROR_OR_INTERRUPTED"
    start=monotonic()
    from .live_preview import PreviewPublisher
    publisher=PreviewPublisher(root,night=night_preview,sky=sky) if dashboard else None
    preview_stats=None
    archive.start()
    try:
        with (root/"analysis.jsonl").open("x",encoding="utf-8") as log:
            with worker:
                for frame in worker:
                    shape=tuple(frame.image.shape)
                    gap=previous is not None and (frame.index!=previous+1 or shape!=previous_shape or frame.generation!=previous_generation)
                    if gap: detector.history.clear()
                    t=perf_counter()
                    detection=detector.process(frame.image)
                    detector_seconds+=perf_counter()-t
                    t=perf_counter()
                    linking=tracker.step(frame.index,detection.blobs,discontinuity=gap)
                    tracking_seconds+=perf_counter()-t
                    quality=timing.sample(frame)
                    if pts_monitor is not None:pts_monitor.sample(frame.presentation_timestamp)
                    row=dict(type="frame",index=frame.index,source_frame_index=frame.source_frame_index,arrival_utc=frame.arrival_utc,
                             arrival_monotonic_ns=frame.arrival_monotonic_ns,
                             media_position_ms=frame.media_position_ms,presentation_timestamp=frame.presentation_timestamp,exposure_utc=None,
                             timing_status=frame.timing_status,discontinuity=gap,
                             generation=frame.generation,time_quality=quality,image_shape=list(shape),
                             detection=asdict(detection),tracking=linking)
                    t=perf_counter()
                    log.write(json.dumps(row,allow_nan=False)+"\n")
                    log_seconds+=perf_counter()-t
                    archive.submit(frame.index,frame.image,
                        dict(source_frame_index=frame.source_frame_index,arrival_utc=frame.arrival_utc,media_position_ms=frame.media_position_ms,presentation_timestamp=frame.presentation_timestamp,
                             timing_status=frame.timing_status,generation=frame.generation,time_quality=quality),
                        bool(detection.blobs),discontinuity=gap,_owned_readonly=True)
                    count+=1
                    components+=len(detection.blobs)
                    if publisher is not None:
                        elapsed_now=monotonic()-start
                        publisher.offer(frame.image,row,dict(processed_frames=count,pixel_components=components,
                            host_average_processing_fps=count/elapsed_now if elapsed_now>0 else None,
                            capture_read=worker.read_count,capture_queue_drops=worker.dropped,capture_queue_depth=worker.queue.qsize(),capture_queue_capacity=worker.queue.maxsize,
                            archive_submitted=archive.submitted,archive_processed=archive.written,archive_queue_depth=archive.queue.qsize(),archive_queue_capacity=archive.queue.maxsize,
                            events_started=recorder.event_count,evidence_png_bytes=recorder.saved_bytes,session_png_bytes_limit=session_bytes,
                            counter_scope='ASYNCHRONOUS_HOST_SNAPSHOT_NOT_SENSOR_LOSS'))
                    previous,previous_shape,previous_generation=frame.index,shape,frame.generation
                    publish()
                    if control.stop_requested():
                        reason='USER_STOP'
                        break
                    if preview:
                        display=frame.image.copy()
                        for a in linking["assignments"]:
                            blob=detection.blobs[a["component"]]
                            xy=(round(blob.x),round(blob.y))
                            cv.circle(display,xy,8,(0,255,255),1)
                            cv.putText(display,str(a["track_id"]),xy,cv.FONT_HERSHEY_SIMPLEX,.5,(0,255,255),1)
                        cv.imshow("SagaAstro candidates - Q to stop",display)
                        if cv.waitKey(1)&255 in (ord("q"),27):
                            reason="USER_STOP"
                            break
                    if limit is not None and count>=limit:
                        reason="FRAME_LIMIT"
                        break
                else:
                    reason="USER_STOP" if control.stop_requested() else "REQUESTED_RANGE_END" if worker.reason=="REQUESTED_RANGE_END" else "EOF_OR_DECODE_FAILURE"
            # Do not hide a producer failure merely because consumer hit its limit.
            if worker.error is not None: raise RuntimeError("capture worker failed") from worker.error
            log.write(json.dumps(dict(type="final_tracks",tracks=tracker.finish()),allow_nan=False)+"\n")
        publish('FINALIZING',True)
        archive.finish(reason)
    except BaseException:
        publish('ERROR',True)
        try:
            if not archive.closed: archive.finish("ERROR_OR_INTERRUPTED")
        except Exception: pass
        raise
    finally:
        if publisher is not None:preview_stats=publisher.finish()
        if preview: cv.destroyAllWindows()
    elapsed=monotonic()-start
    final_hash=None
    source_integrity="NOT_ESTABLISHED"
    if source_hash is not None:
        try:
            with Path(source).open("rb") as f:
                final_hash=hashlib.file_digest(f,"sha256").hexdigest()
            source_integrity="ENDPOINT_HASH_MATCH" if final_hash==source_hash else "ENDPOINT_HASH_MISMATCH"
        except OSError:
            source_integrity="FINAL_HASH_UNAVAILABLE"
    range_report=None
    if recorded:
        range_report=dict(start_frame=start_frame,end_frame_exclusive=end_frame,requested_count=requested_count,
            first_source_frame=start_frame if count else None,last_source_frame=start_frame+count-1 if count else None,
            skipped_frames=worker.skipped_frames,decoded_range_count=count,
            status=('REQUESTED_COUNT_PROCESSED' if requested_count is not None and count==requested_count else 'USER_STOPPED' if reason=='USER_STOP' else 'REQUESTED_COUNT_NOT_REACHED' if requested_count is not None or worker.skipped_frames<start_frame or count==0 else 'EOF_OR_DECODE_FAILURE_UNRESOLVED'),
            timestamp_basis='DECODED_PRESENTATION_TIMESTAMP' if decoder=='pyav' else 'BACKEND_MEDIA_POSITION_UNVERIFIED',capture_utc=None,
            presentation_timing=pts_monitor.report() if pts_monitor is not None else None)
    summary=dict(recorded_range=range_report,source_sha256_at_end=final_hash,source_integrity=source_integrity,termination=reason,processed_frames=count,pixel_components=components,
        host_processing_fps=count/elapsed if elapsed>0 else None,
        stage_wall_seconds=dict(detector=detector_seconds,tracking=tracking_seconds,frame_log=log_seconds),
        capture=worker.stats(),archive=archive.stats(),device_losses="NOT_ESTABLISHED",
        scientific_status="NOT_ESTABLISHED")
    summary['progress_publication_errors']=control.errors if progress else None
    summary['dashboard_preview']=preview_stats
    write_json(root/"summary.json",summary)
    publish('FINISHED',True)
    return summary

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--file",type=Path)
    modes.add_argument("--camera",type=int)
    parser.add_argument("--session",type=Path,required=True,help="new local directory; may contain site data")
    parser.add_argument("--db",type=Path)
    parser.add_argument("--profile",help="profile UUID")
    parser.add_argument("--revision",type=int,help="exact stored profile revision")
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--dashboard",action="store_true",help="local bounded latest-only preview packet; requires progress")
    parser.add_argument("--sky-config",type=Path,help="local fixed-prior sky prediction configuration (dashboard only)")
    parser.add_argument("--night-preview",action="store_true",help="red diagnostic preview only")
    parser.add_argument("--progress",action="store_true",help="local progress.json and cooperative stop.request")
    parser.add_argument("--max-frames",type=int)
    parser.add_argument("--decoder",choices=("opencv","pyav"),default="opencv")
    parser.add_argument("--start-frame",type=int,default=0,help="zero-based decoded source index")
    parser.add_argument("--end-frame",type=int,help="exclusive decoded source index")
    parser.add_argument("--reconnect-attempts",type=int,default=0,help="opt-in live camera reopen attempts")
    parser.add_argument("--png-compression",type=int,choices=range(10),help="lossless PNG level; default uses OpenCV default")
    parser.add_argument("--archive-policy",choices=("eager","deferred"),default="eager")
    parser.add_argument("--capture-queue",type=int,default=4,choices=range(1,33))
    parser.add_argument("--archive-queue",type=int,default=2,choices=range(1,17))
    parser.add_argument("--encode-workers",type=int,default=1,choices=range(1,5),help="deferred trigger/pre-roll batch workers")
    parser.add_argument("--ring-mb",type=int,default=32,help="ring payload limit in MiB; decoded pixels for deferred policy")
    parser.add_argument("--pre-frames",type=int,default=5)
    parser.add_argument("--post-frames",type=int,default=5)
    parser.add_argument("--resource-monitor",action="store_true",help="save local bounded process resource samples on successful session")
    args=parser.parse_args()
    try:
        from contextlib import nullcontext
        from .resource_monitor import ResourceMonitor
        monitor=ResourceMonitor(args.session.parent) if args.resource_monitor else None
        with (monitor if monitor is not None else nullcontext()):
            result=observe(args.file if args.file is not None else args.camera,args.session,
            snapshot=profile_snapshot(args.db,args.profile,args.revision),preview=args.preview,limit=args.max_frames,
            pre=args.pre_frames,post=args.post_frames,reconnect_attempts=args.reconnect_attempts,png_compression=args.png_compression,archive_policy=args.archive_policy,ring_bytes=args.ring_mb*1024*1024,queue_capacity=args.capture_queue,
            archive_queue_capacity=args.archive_queue,encode_workers=args.encode_workers,start_frame=args.start_frame,end_frame=args.end_frame,progress=args.progress,decoder=args.decoder,dashboard=args.dashboard,night_preview=args.night_preview,sky_config=args.sky_config)
        if monitor is not None:
            write_json(args.session/"resources.json",monitor.report())
    except (OSError,ValueError,RuntimeError,KeyError) as error:
        parser.exit(1,f"Observation error: {error}\n")
    print(json.dumps(result,indent=2))
    if result["source_integrity"] in ("ENDPOINT_HASH_MISMATCH","FINAL_HASH_UNAVAILABLE"):
        return 2
    if result["recorded_range"] is not None and result["recorded_range"]["status"]=="REQUESTED_COUNT_NOT_REACHED":
        return 2
    return 0

if __name__=="__main__": raise SystemExit(main())
