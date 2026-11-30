"""Build a local observation child-process command without a shell."""
from pathlib import Path
from uuid import UUID
import sys

def observation_command(source,session,db,profile,revision,*,archive_policy="eager",ring_mb=32,resource_monitor=False):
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
        path=Path(source).resolve(strict=True)
        if not path.is_file() or path.suffix.lower() not in {".mp4",".avi",".mov",".mkv",".webm",".m4v"}:
            raise ValueError("select supported local video")
        mode=["--file",str(path)]
    args=[sys.executable,"-m","sagaastro.observe",*mode,"--session",str(session),
            "--db",str(db),"--profile",profile,"--revision",str(revision),"--preview","--archive-policy",archive_policy,"--ring-mb",str(ring_mb)]
    if resource_monitor:args.append("--resource-monitor")
    return args
