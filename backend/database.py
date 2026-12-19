import csv
import io
import json
import sqlite3
import time


class Database:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS baseline (
                source TEXT, channel INTEGER, threshold REAL, noise REAL,
                PRIMARY KEY(source, channel));
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY, source TEXT, label TEXT, start REAL, end REAL,
                sensitivity INTEGER, threshold REAL, noise_ref REAL, interrupted INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS samples (
                session INTEGER REFERENCES sessions ON DELETE CASCADE,
                time REAL, seq INTEGER, timestamp_us INTEGER, channel INTEGER, rssi_dbm INTEGER,
                noise_dbm INTEGER, amplitude REAL, score REAL, intensity INTEGER, state TEXT,
                gap_s REAL, bins TEXT);
            CREATE INDEX IF NOT EXISTS recordings ON samples(session,time);
            CREATE TABLE IF NOT EXISTS events (source TEXT, time REAL, state TEXT);
            CREATE INDEX IF NOT EXISTS history ON events(source,time);
            UPDATE sessions SET interrupted=1, end=COALESCE(
                (SELECT MAX(time) FROM samples WHERE session=sessions.id),start) WHERE end IS NULL;
        """)

    def baseline(self, source, channel):
        row = self.db.execute("SELECT threshold, noise FROM baseline WHERE source=? AND channel=?",
                              (source, channel)).fetchone()
        return tuple(row) if row else None

    def save(self, source, channel, baseline):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO baseline VALUES (?,?,?,?)",
                            (source, channel, *baseline))

    def event(self, source, stamp, state):
        with self.db:
            self.db.execute("INSERT INTO events VALUES (?,?,?)", (source, stamp, state))
            self.db.execute("DELETE FROM events WHERE source=? AND time<?", (source, stamp-604800))

    def history(self, source):
        return [dict(r) for r in self.db.execute(
            "SELECT time,state FROM events WHERE source=? AND time>? ORDER BY time DESC LIMIT 100",
            (source, time.time()-604800))]

    def start(self, source, label, detector):
        with self.db:
            return self.db.execute("""
                INSERT INTO sessions(source,label,start,sensitivity,threshold,noise_ref)
                VALUES (?,?,?,?,?,?)""",
                (source, label, time.time(), detector.sensitivity, *detector.baseline)).lastrowid

    def sample(self, session, point, frame, detector, state, gap):
        with self.db:
            self.db.execute("INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (session, point["t"], frame.seq, frame.timestamp, frame.channel,
                             frame.rssi, frame.noise, point["a"], detector.score,
                             detector.intensity, state, gap, json.dumps(point["bins"])))

    def stop(self, session, interrupted=False):
        with self.db:
            self.db.execute("UPDATE sessions SET end=?, interrupted=? WHERE id=?",
                            (time.time(), interrupted, session))

    def sessions(self, source):
        return [dict(r) for r in self.db.execute("""
            SELECT * FROM sessions WHERE source=? ORDER BY id DESC""", (source,))]

    def export(self, source, session):
        cursor = self.db.execute("""
            SELECT source,label,start,end,interrupted,sensitivity,threshold,noise_ref,samples.*
            FROM samples JOIN sessions ON sessions.id=samples.session
            WHERE source=? AND sessions.id=? ORDER BY time""", (source, session))
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([c[0] for c in cursor.description])
        for row in cursor:
            writer.writerow(row)
            if buf.tell() > 65536:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue()

    def delete(self, source):
        with self.db:
            for table in ("sessions", "events", "baseline"):
                self.db.execute(f"DELETE FROM {table} WHERE source=?", (source,))
