"""Build a local observation child-process command without a shell."""
from pathlib import Path
from uuid import UUID
import sys

def observation_command(source,session,db,profile,revision):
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
    return [sys.executable,"-m","sagaastro.observe",*mode,"--session",str(session),
            "--db",str(db),"--profile",profile,"--revision",str(revision),"--preview"]
