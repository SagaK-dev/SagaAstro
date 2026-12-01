"""Explicit local exports, imports and non-destructive database backups."""
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from .config import SCHEMA_VERSION, validate, utc_now
from .store import Store

MAX_PROFILE_BYTES = 1024 * 1024

def _publish_new(target, writer):
    """Publish a completed temporary file without overwriting any destination.

    Hard links are atomic and fail if target exists. Unsupported filesystems
    fail closed rather than falling back to a partially visible output.
    """
    target = Path(target)
    fd, tmp = tempfile.mkstemp(prefix=".sagaastro-", dir=target.parent)
    os.close(fd)
    try:
        writer(Path(tmp))
        with open(tmp, "r+b") as handle:
            # Windows FlushFileBuffers requires a writable handle.
            os.fsync(handle.fileno())
        os.link(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return target

def export_profile(store, profile_id, target):
    record = store.get(profile_id)
    # Export contains precise coordinates if entered. UI requires confirmation.
    envelope = dict(format="SagaAstro-profile", schema_version=SCHEMA_VERSION,
                    exported_at=utc_now(), name=record["name"], config=record["config"])
    def write(path):
        path.write_text(json.dumps(envelope, ensure_ascii=False, indent=2, allow_nan=False),
                        encoding="utf-8")
    return _publish_new(target, write)

def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result

def import_profile(store, source):
    with Path(source).open("rb") as handle:
        data = handle.read(MAX_PROFILE_BYTES + 1)
    if len(data) > MAX_PROFILE_BYTES:
        raise ValueError("profile file exceeds 1 MiB")
    payload = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs)
    if not isinstance(payload, dict) or set(payload) != {
        "format", "schema_version", "exported_at", "name", "config"
    }:
        raise ValueError("invalid profile envelope")
    if payload["format"] != "SagaAstro-profile" or type(payload["schema_version"]) is not int or payload["schema_version"] != SCHEMA_VERSION:
        raise ValueError("unsupported profile schema")
    if not isinstance(payload["exported_at"], str):
        raise ValueError("invalid export timestamp")
    # Never import IDs, revision history or calibration claims as trusted data.
    return store.create(payload["name"], validate(payload["config"]))

def _check_db(db):
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError("database integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("database foreign key check failed")
    if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        raise ValueError("unsupported backup schema")

def backup_database(store, target):
    def write(path):
        with store.connection() as source, closing(sqlite3.connect(path)) as dest:
            source.backup(dest)
            _check_db(dest)
    return _publish_new(target, write)

def recover_to_new_database(backup, target):
    """Recover into a NEW path; the original database is never overwritten."""
    source_path = Path(backup).resolve(strict=True)
    def write(path):
        with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as source:
            _check_db(source)
            tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"profiles", "revisions"} <= tables:
                raise ValueError("backup is missing SagaAstro tables")
            with closing(sqlite3.connect(path)) as dest:
                source.backup(dest)
                _check_db(dest)
        # Validate all stored revision payloads without trusting calibration.
        check = Store(path)
        with check.connection() as db:
            keys = list(db.execute("SELECT profile_id,revision FROM revisions"))
            missing = db.execute("SELECT 1 FROM profiles p LEFT JOIN revisions r "
                                 "ON p.id=r.profile_id AND p.current_revision=r.revision "
                                 "WHERE r.profile_id IS NULL LIMIT 1").fetchone()
        if missing:
            raise ValueError("backup has a missing current revision")
        for profile_id, revision in keys:
            check.get(profile_id, revision)
    return _publish_new(target, write)
