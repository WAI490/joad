import hashlib
import sqlite3
import time
from pathlib import Path


def url_key(url: str, quality: str) -> str:
    return hashlib.sha256(f"{quality}\n{url}".encode()).hexdigest()


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY,
                first_seen INTEGER NOT NULL,
                downloads INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS cache(
                key TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                quality TEXT NOT NULL,
                file_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                title TEXT,
                created INTEGER NOT NULL,
                hits INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        self.conn.commit()

    def touch_user(self, user_id: int) -> None:
        self.conn.execute(
            "INSERT INTO users(id, first_seen) VALUES(?, ?) ON CONFLICT(id) DO NOTHING",
            (user_id, int(time.time())),
        )
        self.conn.commit()

    def bump_user(self, user_id: int) -> None:
        self.touch_user(user_id)
        self.conn.execute("UPDATE users SET downloads = downloads + 1 WHERE id = ?", (user_id,))
        self.conn.commit()

    def cache_get(self, url: str, quality: str):
        row = self.conn.execute(
            "SELECT * FROM cache WHERE key = ?", (url_key(url, quality),)
        ).fetchone()
        if row:
            self.conn.execute("UPDATE cache SET hits = hits + 1 WHERE key = ?", (row["key"],))
            self.conn.commit()
        return row

    def cache_put(self, url: str, quality: str, file_id: str, kind: str, title: str) -> None:
        self.conn.execute(
            """INSERT INTO cache(key, url, quality, file_id, kind, title, created)
               VALUES(?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET file_id = excluded.file_id,
                   kind = excluded.kind, title = excluded.title, created = excluded.created""",
            (url_key(url, quality), url, quality, file_id, kind, title, int(time.time())),
        )
        self.conn.commit()

    def stats(self) -> dict:
        q = lambda sql: self.conn.execute(sql).fetchone()[0]
        return {
            "users": q("SELECT COUNT(*) FROM users"),
            "downloads": q("SELECT COALESCE(SUM(downloads), 0) FROM users"),
            "cached": q("SELECT COUNT(*) FROM cache"),
            "cache_hits": q("SELECT COALESCE(SUM(hits), 0) FROM cache"),
        }
