"""Dedicated local reference storage; atomic CAS + idempotency + teacher events."""
from contextlib import contextmanager,closing
from pathlib import Path
import sqlite3

from .common import APIError,encoded,digest,require
import json

APPLICATION_ID=0x50544350
MAX_DOCUMENT=32*1024*1024


class SQLiteStore:
    def __init__(self,path):
        self.path=Path(path).resolve()
        require(self.path.name.endswith('.ptcgplay.sqlite3'),500,'dedicated_store_required')
        self.path.parent.mkdir(parents=True,exist_ok=True)
        try:
            with self.path.open('xb'):pass
            created=True
        except FileExistsError:created=False
        with closing(sqlite3.connect(self.path)) as db:
            if created:
                db.executescript(f'''PRAGMA application_id={APPLICATION_ID}; PRAGMA user_version=1;
                CREATE TABLE games(id TEXT PRIMARY KEY,owner TEXT NOT NULL,revision INTEGER NOT NULL,document TEXT NOT NULL,hash TEXT NOT NULL);
                CREATE TABLE requests(owner TEXT NOT NULL,id TEXT NOT NULL,payload_hash TEXT NOT NULL,game_id TEXT NOT NULL,response TEXT NOT NULL,PRIMARY KEY(owner,id));
                CREATE TABLE events(game_id TEXT NOT NULL,revision INTEGER NOT NULL,teacher TEXT,PRIMARY KEY(game_id,revision),FOREIGN KEY(game_id) REFERENCES games(id));''')
            require(db.execute('PRAGMA application_id').fetchone()[0]==APPLICATION_ID
                    and db.execute('PRAGMA user_version').fetchone()[0]==1,500,'store_identity_mismatch')
            require(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],500,'store_integrity_failed')
        # Existing unrelated files are never migrated or initialized.

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,timeout=5)
        try:
            db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA synchronous=FULL')
            yield db
        finally:db.close()

    @staticmethod
    def _receipt(db,owner,request_id,payload_hash):
        row=db.execute('SELECT payload_hash,response FROM requests WHERE owner=? AND id=?',(owner,request_id)).fetchone()
        if row:
            require(row[0]==payload_hash,409,'request_id_conflict')
            return json.loads(row[1])

    def receipt(self,owner,request_id,payload_hash):
        with self.connect() as db:return self._receipt(db,owner,request_id,payload_hash)

    def load(self,owner,game_id):
        with self.connect() as db:row=db.execute('SELECT revision,document,hash FROM games WHERE id=? AND owner=?',(game_id,owner)).fetchone()
        require(row is not None,404,'game_not_found')
        document=json.loads(row[1]);require(digest(document)==row[2],409,'stored_document_mismatch')
        return row[0],document

    def commit(self,owner,request_id,payload_hash,game_id,expected,document,response,teacher):
        require(document['revision']==(0 if expected is None else expected+1),409,'saved_revision_mismatch')
        raw=encoded(document);require(len(raw.encode())<=MAX_DOCUMENT,409,'saved_game_size_limit')
        with self.connect() as db:
            try:
                db.execute('BEGIN IMMEDIATE')
                previous=self._receipt(db,owner,request_id,payload_hash)
                if previous is not None:db.rollback();return previous
                current=db.execute('SELECT owner,revision FROM games WHERE id=?',(game_id,)).fetchone()
                if expected is None:require(current is None,409,'game_exists')
                else:
                    require(current is not None and current[0]==owner,404,'game_not_found')
                    require(current[1]==expected,409,'revision_conflict')
                revision=0 if expected is None else expected+1
                db.execute('INSERT INTO games VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,document=excluded.document,hash=excluded.hash',
                           (game_id,owner,revision,raw,digest(document)))
                db.execute('INSERT INTO requests VALUES(?,?,?,?,?)',(owner,request_id,payload_hash,game_id,encoded(response)))
                db.execute('INSERT INTO events VALUES(?,?,?)',(game_id,revision,encoded(teacher) if teacher else None))
                db.commit();return response
            except BaseException:
                db.rollback();raise
