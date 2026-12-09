"""SQLite for local runs and PostgreSQL for hosted deployments."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import re
import secrets
import sqlite3

from settings import DATABASE_URL, DB_PATH


class Store:
    def __init__(self, path=DB_PATH, database_url=DATABASE_URL):
        self.database_url = database_url.strip()
        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql://" + self.database_url[len("postgres://"):]
        self.use_postgres = self.database_url.startswith("postgresql://")
        self.path = Path(path)
        if self.use_postgres:
            self._init_postgres()
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._init_sqlite()

    def _init_sqlite(self):
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS receipts (
                    id INTEGER PRIMARY KEY,
                    guild INTEGER NOT NULL,
                    buyer INTEGER NOT NULL,
                    display_name TEXT NOT NULL,
                    username TEXT NOT NULL,
                    product TEXT NOT NULL,
                    item TEXT NOT NULL,
                    cents INTEGER NOT NULL CHECK(cents > 0),
                    sequence INTEGER NOT NULL,
                    order_id TEXT NOT NULL UNIQUE,
                    token TEXT NOT NULL UNIQUE,
                    paid_at TEXT NOT NULL,
                    UNIQUE(buyer, product, sequence)
                );
            """)

    def _init_postgres(self):
        import psycopg
        with psycopg.connect(self.database_url) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS receipts (
                id BIGSERIAL PRIMARY KEY,
                guild BIGINT NOT NULL,
                buyer BIGINT NOT NULL,
                display_name TEXT NOT NULL,
                username TEXT NOT NULL,
                product TEXT NOT NULL,
                item TEXT NOT NULL,
                cents INTEGER NOT NULL CHECK(cents > 0),
                sequence BIGINT NOT NULL,
                order_id TEXT NOT NULL UNIQUE,
                token TEXT NOT NULL UNIQUE,
                paid_at TIMESTAMPTZ NOT NULL,
                UNIQUE(buyer, product, sequence)
            )""")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _product_id(product):
        # Keep IDs compact; preserve Boost unless a duration makes it redundant.
        words = re.findall(r"[a-z0-9]+", product)
        has_duration = any(word in {"month", "months", "year", "years", "mo", "mos"}
                           for word in words) or any(re.fullmatch(r"\d+[my]", word) for word in words)
        if has_duration:
            words = [word for word in words if word != "boost"]
        compact = "".join({"month": "m", "months": "m", "year": "y", "years": "y"}.get(word, word)
                          for word in words)
        return (compact or "item").capitalize()

    def create_receipt(self, guild, buyer, display_name, username, item, cents):
        product = item.casefold()
        prefix = f"{self._product_id(product)}-{buyer}-"
        token = secrets.token_urlsafe(32)
        paid_at = datetime.now(timezone.utc)
        if self.use_postgres:
            import psycopg
            from psycopg.rows import dict_row
            with psycopg.connect(self.database_url, row_factory=dict_row) as db:
                with db.cursor() as cur:
                    lock_key = f"vaultrix:{buyer}:{prefix}"
                    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (lock_key,))
                    cur.execute("SELECT COALESCE(MAX(sequence), 0) + 1 AS seq FROM receipts "
                                "WHERE buyer=%s AND order_id LIKE %s", (buyer, prefix + "%"))
                    sequence = cur.fetchone()["seq"]
                    cur.execute("""INSERT INTO receipts
                        (guild,buyer,display_name,username,product,item,cents,sequence,order_id,token,paid_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                        (guild, buyer, display_name, username, product, item, cents, sequence,
                         f"{prefix}{sequence}", token, paid_at))
                    return cur.fetchone()

        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            sequence = db.execute("SELECT COALESCE(MAX(sequence), 0) + 1 FROM receipts "
                                  "WHERE buyer=? AND order_id LIKE ?", (buyer, prefix + "%")).fetchone()[0]
            cursor = db.execute("""INSERT INTO receipts
                (guild,buyer,display_name,username,product,item,cents,sequence,order_id,token,paid_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (guild, buyer, display_name, username, product, item, cents, sequence,
                 f"{prefix}{sequence}", token, paid_at.isoformat()))
            return db.execute("SELECT * FROM receipts WHERE id=?", (cursor.lastrowid,)).fetchone()

    def receipt(self, token):
        if self.use_postgres:
            import psycopg
            from psycopg.rows import dict_row
            with psycopg.connect(self.database_url, row_factory=dict_row) as db:
                return db.execute("SELECT * FROM receipts WHERE token=%s", (token,)).fetchone()
        with self.connection() as db:
            return db.execute("SELECT * FROM receipts WHERE token=?", (token,)).fetchone()

    def ping(self):
        if self.use_postgres:
            import psycopg
            with psycopg.connect(self.database_url) as db:
                db.execute("SELECT 1")
        else:
            with self.connection() as db:
                db.execute("SELECT 1")
