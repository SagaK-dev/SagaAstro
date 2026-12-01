"""Build a local observation child-process command without a shell."""
from pathlib import Path
from uuid import UUID
import sys

def observation_command(source,session,db,profile,revision,*,archive_policy="eager",ring_mb=32,resource_monitor=False,
                        capture_queue=4,archive_queue=2,encode_workers=1,start_frame=0,end_frame=None,preview=True,progress=False,decoder='opencv',dashboard=False,night_preview=False,sky_config=None):
    if sky_config is not None and not dashboard:raise ValueError('sky configuration requires dashboard')
    if type(dashboard) is not bool or type(night_preview) is not bool or (dashboard and not progress) or (night_preview and not dashboard):raise ValueError('invalid dashboard policy')
    if decoder not in ('opencv','pyav') or (type(source) is int and decoder!='opencv'):raise ValueError('invalid decoder for source')
    from .video_input import frame_range,video_path
    frame_range(start_frame,end_frame)
    if type(preview) is not bool or type(progress) is not bool or (type(source) is int and (start_frame or end_frame is not None or (not preview and not dashboard))):
        raise ValueError('invalid source range or preview policy')
    if type(capture_queue) is not int or not 1<=capture_queue<=32 or type(archive_queue) is not int or not 1<=archive_queue<=16 or type(encode_workers) is not int or not 1<=encode_workers<=4 or (archive_policy=="eager" and encode_workers!=1):
        raise ValueError("invalid queue or parallel encoding settings")
    if archive_policy not in ("eager","deferred") or type(ring_mb) is not int or not 1<=ring_mb<=512 or type(resource_monitor) is not bool:
        raise ValueError("invalid launch policy")
    if type(revision) is not int or revision<1: raise ValueError("invalid profile revision")
    profile=str(UUID(profile))
    session=Path(session).expanduser().resolve()
    if session.exists(): raise FileExistsError("session directory must not exist")
    db=Path(db).resolve(strict=True)
    if not db.is_file(): raise ValueError("profile database must be a file")
    if type(source) is int:
        if not 0<=source<=63: raise ValueError("invalid camera index")
        mode=["--camera",str(source)]
    else:
        path=video_path(source)
        mode=["--file",str(path)]
    args=[sys.executable,"-m","sagaastro.observe",*mode,"--session",str(session),
            "--db",str(db),"--profile",profile,"--revision",str(revision),"--archive-policy",archive_policy,"--ring-mb",str(ring_mb),
            "--capture-queue",str(capture_queue),"--archive-queue",str(archive_queue),"--encode-workers",str(encode_workers)]
    if preview:args.append("--preview")
    if progress:args.append("--progress")
    if dashboard:args.append("--dashboard")
    if night_preview:args.append("--night-preview")
    if sky_config is not None:
        path=Path(sky_config).resolve(strict=True)
        if not path.is_file():raise ValueError("sky configuration must be a local file")
        args.extend(["--sky-config",str(path)])
    if type(source) is not int:
        args.extend(["--start-frame",str(start_frame),"--decoder",decoder])
        if end_frame is not None:args.extend(["--end-frame",str(end_frame)])
    if resource_monitor:args.append("--resource-monitor")
    return args
