import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "radar_state.db")


def get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS seen_items (
            item_hash TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            score INTEGER DEFAULT 0,
            category TEXT DEFAULT '',
            payload_json TEXT DEFAULT '{}',
            vip_sent_at TEXT,
            public_due_at TEXT,
            public_sent_at TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS vip_members (
            telegram_user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            plan TEXT DEFAULT 'monthly_19',
            payment_rail TEXT DEFAULT '',
            payment_ref TEXT DEFAULT '',
            invite_link TEXT DEFAULT '',
            status TEXT DEFAULT 'active',
            activated_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS used_txids (
            txid TEXT PRIMARY KEY,
            telegram_user_id INTEGER NOT NULL,
            amount_usdt REAL NOT NULL,
            verified_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def make_item_hash(source: str, unique_key: str) -> str:
    return hashlib.sha256(f"{source}:{unique_key}".encode("utf-8")).hexdigest()[:24]


def is_seen(conn: sqlite3.Connection, item_hash: str) -> bool:
    row = conn.execute("SELECT 1 FROM seen_items WHERE item_hash = ?", (item_hash,)).fetchone()
    return row is not None


def record_vip_item(conn: sqlite3.Connection, item: dict, delay_minutes: int = 30) -> None:
    now = datetime.now(timezone.utc)
    due = now + timedelta(minutes=delay_minutes)
    conn.execute(
        """
        INSERT OR IGNORE INTO seen_items (
            item_hash, source, title, url, score, category, payload_json,
            vip_sent_at, public_due_at, public_sent_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
        """,
        (
            item["item_hash"],
            item["source"],
            item["title"],
            item["url"],
            int(item["score"]),
            item.get("category", ""),
            json.dumps(item, ensure_ascii=False),
            now.isoformat(),
            due.isoformat(),
            now.isoformat(),
        ),
    )
    conn.commit()


def record_seen_skipped(conn: sqlite3.Connection, item: dict) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT OR IGNORE INTO seen_items (
            item_hash, source, title, url, score, category, payload_json,
            vip_sent_at, public_due_at, public_sent_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?)
        """,
        (
            item["item_hash"],
            item["source"],
            item["title"],
            item["url"],
            int(item.get("score", 0)),
            item.get("category", ""),
            json.dumps(item, ensure_ascii=False),
            now,
        ),
    )
    conn.commit()


def fetch_due_public_items(conn: sqlite3.Connection) -> list[dict]:
    now_iso = datetime.now(timezone.utc).isoformat()
    rows = conn.execute(
        """
        SELECT item_hash, payload_json FROM seen_items
        WHERE vip_sent_at IS NOT NULL AND public_sent_at IS NULL AND public_due_at <= ?
        ORDER BY score DESC LIMIT 10
        """,
        (now_iso,),
    ).fetchall()
    out: list[dict] = []
    for r in rows:
        try:
            d = json.loads(r["payload_json"])
            d["item_hash"] = r["item_hash"]
            out.append(d)
        except Exception:
            pass
    return out


def mark_public_sent(conn: sqlite3.Connection, item_hash: str) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute("UPDATE seen_items SET public_sent_at = ? WHERE item_hash = ?", (now_iso, item_hash))
    conn.commit()


def upsert_vip_member(
    conn: sqlite3.Connection,
    telegram_user_id: int,
    username: str,
    payment_rail: str,
    payment_ref: str,
    invite_link: str,
    days: int = 30,
) -> str:
    now = datetime.now(timezone.utc)
    expires = (now + timedelta(days=days)).isoformat()
    conn.execute(
        """
        INSERT INTO vip_members (
            telegram_user_id, username, plan, payment_rail, payment_ref,
            invite_link, status, activated_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)
        ON CONFLICT(telegram_user_id) DO UPDATE SET
            username=excluded.username,
            payment_rail=excluded.payment_rail,
            payment_ref=excluded.payment_ref,
            invite_link=excluded.invite_link,
            status='active',
            expires_at=excluded.expires_at
        """,
        (telegram_user_id, username, f"monthly_{days}d", payment_rail, payment_ref, invite_link, now.isoformat(), expires),
    )
    conn.commit()
    return expires


def is_txid_used(conn: sqlite3.Connection, txid: str) -> bool:
    row = conn.execute("SELECT 1 FROM used_txids WHERE txid = ?", (txid.lower().strip(),)).fetchone()
    return row is not None


def record_used_txid(conn: sqlite3.Connection, txid: str, telegram_user_id: int, amount_usdt: float) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT OR IGNORE INTO used_txids (txid, telegram_user_id, amount_usdt, verified_at) VALUES (?, ?, ?, ?)",
        (txid.lower().strip(), telegram_user_id, float(amount_usdt), now_iso),
    )
    conn.commit()
