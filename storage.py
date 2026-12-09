"""One SQLite connection per operation, shared by the bot and the website."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import re
import secrets
import sqlite3


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tickets (
                    channel INTEGER PRIMARY KEY,
                    guild INTEGER NOT NULL,
                    buyer INTEGER NOT NULL,
                    display_name TEXT NOT NULL,
                    username TEXT NOT NULL,
                    product TEXT NOT NULL,
                    item TEXT NOT NULL,
                    cents INTEGER NOT NULL CHECK(cents >= 0),
                    sequence INTEGER,
                    order_id TEXT UNIQUE,
                    token TEXT UNIQUE,
                    paid_at TEXT,
                    locked INTEGER NOT NULL DEFAULT 0,
                    posted INTEGER NOT NULL DEFAULT 0,
                    dm_sent INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(buyer, product, sequence)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_open
                    ON tickets(guild, buyer, product) WHERE paid_at IS NULL;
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

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def create_receipt(self, guild, buyer, display_name, username, item, cents):
        # Allocate the purchase number and save the receipt atomically.
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            product = item.casefold()
            # Keep IDs compact; preserve Boost unless a duration makes it redundant.
            words = re.findall(r"[a-z0-9]+", product)
            has_duration = any(word in {"month", "months", "year", "years", "mo", "mos"}
                               for word in words) or any(re.fullmatch(r"\d+[my]", word) for word in words)
            if has_duration:
                words = [word for word in words if word != "boost"]
            compact = "".join({"month": "m", "months": "m", "year": "y", "years": "y"}.get(word, word)
                              for word in words)
            slug = (compact or "item").capitalize()
            # Count by the actual product ID namespace, including older receipts
            # whose display name differs but produced the same compact ID.
            prefix = f"{slug}-{buyer}-"
            seq = db.execute("SELECT COALESCE(MAX(sequence), 0) + 1 FROM receipts "
                             "WHERE buyer=? AND order_id LIKE ?", (buyer, prefix + "%")).fetchone()[0]
            cursor = db.execute("""INSERT INTO receipts
                (guild,buyer,display_name,username,product,item,cents,sequence,order_id,token,paid_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (guild, buyer, display_name, username, product, item, cents, seq,
                 f"{slug}-{buyer}-{seq}", secrets.token_urlsafe(32), datetime.now(timezone.utc).isoformat()))
            return db.execute("SELECT * FROM receipts WHERE id=?", (cursor.lastrowid,)).fetchone()

    def receipt(self, token):
        with self.connection() as db:
            return db.execute("SELECT * FROM receipts WHERE token=?", (token,)).fetchone()
