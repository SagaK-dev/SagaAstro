"""Local transactional profile and immutable revision storage."""
import json
import sqlite3
from pathlib import Path
from uuid import uuid4
from contextlib import contextmanager

from . import __version__
from .config import SCHEMA_VERSION, defaults, validate, utc_now, calibration_after_edit

class ConflictError(RuntimeError):
    pass

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA foreign_keys = ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise ValueError(f"unsupported database schema: {version}")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL,
                    current_revision INTEGER NOT NULL CHECK(current_revision > 0),
                    created_at TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS revisions (
                    profile_id TEXT NOT NULL REFERENCES profiles(id),
                    revision INTEGER NOT NULL,
                    timestamp TEXT NOT NULL,
                    schema_version INTEGER NOT NULL,
                    software_version TEXT NOT NULL,
                    calibration TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    PRIMARY KEY(profile_id, revision)
                );
            """)
            if version == 0:
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def name_checked(name):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 128:
            raise ValueError("profile name must be 1–128 characters")
        return name.strip()

    @staticmethod
    def _insert(db, profile_id, revision, config, calibration):
        db.execute("INSERT INTO revisions VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (profile_id, revision, utc_now(), SCHEMA_VERSION,
                    __version__, calibration, json.dumps(config, allow_nan=False)))

    def create(self, name, config=None):
        config = validate(defaults() if config is None else config)
        profile_id = str(uuid4())
        with self.connection() as db:
            db.execute("INSERT INTO profiles(id,name,current_revision,created_at) VALUES(?,?,1,?)",
                       (profile_id, self.name_checked(name), utc_now()))
            self._insert(db, profile_id, 1, config, "NOT_CALIBRATED")
        return profile_id

    def list(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM profiles WHERE deleted=0 ORDER BY name, id")]

    def get(self, profile_id, revision=None):
        with self.connection() as db:
            row = db.execute("""
                SELECT p.name,p.created_at,p.deleted,r.* FROM profiles p JOIN revisions r
                ON p.id=r.profile_id WHERE p.id=? AND
                r.revision=COALESCE(?,p.current_revision)
            """, (profile_id, revision)).fetchone()
        if row is None:
            raise KeyError(profile_id)
        record = dict(row)
        if record["schema_version"] != SCHEMA_VERSION:
            raise ValueError("unsupported revision schema")
        record["config"] = validate(json.loads(record.pop("config_json")))
        return record

    def update(self, profile_id, config, expected_revision):
        config = validate(config)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT p.current_revision,r.config_json,r.calibration
                FROM profiles p JOIN revisions r ON p.id=r.profile_id
                AND p.current_revision=r.revision WHERE p.id=? AND p.deleted=0
            """, (profile_id,)).fetchone()
            if row is None:
                raise KeyError(profile_id)
            if row["current_revision"] != expected_revision:
                raise ConflictError("profile changed; reopen before saving")
            revision = expected_revision + 1
            state = calibration_after_edit(json.loads(row["config_json"]), config, row["calibration"])
            self._insert(db, profile_id, revision, config, state)
            db.execute("UPDATE profiles SET current_revision=? WHERE id=?", (revision, profile_id))
        return revision

    def duplicate(self, profile_id, name):
        return self.create(name, self.get(profile_id)["config"])

    def rename(self, profile_id, name):
        with self.connection() as db:
            cursor = db.execute("UPDATE profiles SET name=? WHERE id=? AND deleted=0",
                                (self.name_checked(name), profile_id))
            if cursor.rowcount != 1:
                raise KeyError(profile_id)

    def archive(self, profile_id):
        # Soft delete: historical revision identifiers remain resolvable.
        with self.connection() as db:
            cursor = db.execute("UPDATE profiles SET deleted=1 WHERE id=? AND deleted=0",
                                (profile_id,))
            if cursor.rowcount != 1:
                raise KeyError(profile_id)

    def history(self, profile_id):
        with self.connection() as db:
            return [dict(row) for row in db.execute(
                "SELECT revision,timestamp,schema_version,software_version,calibration FROM revisions "
                "WHERE profile_id=? ORDER BY revision", (profile_id,))]
