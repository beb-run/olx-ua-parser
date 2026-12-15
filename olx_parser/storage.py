"""SQLite history store for seen OLX.ua listings, price-drop detection, and saved runs."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from olx_parser.filters import recalculate_ages
from olx_parser.models import Offer, RunSummary


DEFAULT_DB_PATH = Path.home() / ".local" / "share" / "olx-ua-parser" / "history.db"


def get_default_db_path() -> Path:
    env_path = os.environ.get("OLX_DB_PATH")
    if env_path:
        return Path(env_path).expanduser()
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "olx-ua-parser" / "history.db"
    return DEFAULT_DB_PATH


class HistoryStore:
    """Persists seen listings, price history, and search runs in SQLite."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path).expanduser() if db_path else get_default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS search_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    source_label TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    total_fetched INTEGER NOT NULL,
                    new_count INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS listings (
                    offer_id INTEGER PRIMARY KEY,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    last_price REAL,
                    currency TEXT,
                    price_history_json TEXT NOT NULL,
                    offer_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS run_offers (
                    run_id INTEGER NOT NULL,
                    offer_id INTEGER NOT NULL,
                    position INTEGER NOT NULL,
                    is_new INTEGER NOT NULL,
                    price_delta REAL,
                    PRIMARY KEY (run_id, offer_id),
                    FOREIGN KEY (run_id) REFERENCES search_runs(id) ON DELETE CASCADE,
                    FOREIGN KEY (offer_id) REFERENCES listings(offer_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_run_offers_run_pos
                    ON run_offers (run_id, position);
                """
            )

    def record_run(
        self,
        *,
        source_label: str,
        request_data: dict[str, Any],
        offers: list[Offer],
        now: datetime | None = None,
    ) -> tuple[int, list[Offer], int]:
        """Persist a search run and enrich offers with `is_new`, `first_seen_at`, and `price_delta`."""
        ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        now_iso = ref_now.isoformat()

        enriched: list[Offer] = []
        new_count = 0

        with self._connect() as conn:
            existing_rows: dict[int, sqlite3.Row] = {}
            if offers:
                ids = [o.offer_id for o in offers]
                placeholders = ",".join("?" for _ in ids)
                rows = conn.execute(
                    f"SELECT offer_id, first_seen_at, last_price, currency, price_history_json "
                    f"FROM listings WHERE offer_id IN ({placeholders})",
                    ids,
                ).fetchall()
                existing_rows = {int(r["offer_id"]): r for r in rows}

            run_offer_records: list[tuple[int, int, int, float | None]] = []

            for pos, offer in enumerate(offers):
                prev = existing_rows.get(offer.offer_id)
                price_delta: float | None = None

                if prev is None:
                    is_new = True
                    new_count += 1
                    first_seen_dt = ref_now
                    price_history = (
                        [{"at": now_iso, "price": offer.price, "currency": offer.currency}]
                        if offer.price is not None
                        else []
                    )
                else:
                    is_new = False
                    first_seen_dt = datetime.fromisoformat(prev["first_seen_at"])
                    price_history = json.loads(prev["price_history_json"] or "[]")
                    prev_price = prev["last_price"]
                    prev_currency = prev["currency"]
                    if (
                        prev_price is not None
                        and offer.price is not None
                        and (not prev_currency or not offer.currency or prev_currency == offer.currency)
                    ):
                        diff = round(offer.price - float(prev_price), 2)
                        if abs(diff) > 1e-6:
                            price_delta = diff
                            price_history.append(
                                {"at": now_iso, "price": offer.price, "currency": offer.currency}
                            )

                enriched_offer = offer.model_copy(
                    update={
                        "is_new": is_new,
                        "first_seen_at": first_seen_dt,
                        "price_delta": price_delta,
                    }
                )
                enriched.append(enriched_offer)

                conn.execute(
                    """
                    INSERT INTO listings (
                        offer_id, first_seen_at, last_seen_at, last_price, currency,
                        price_history_json, offer_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(offer_id) DO UPDATE SET
                        last_seen_at = excluded.last_seen_at,
                        last_price = excluded.last_price,
                        currency = excluded.currency,
                        price_history_json = excluded.price_history_json,
                        offer_json = excluded.offer_json
                    """,
                    (
                        enriched_offer.offer_id,
                        first_seen_dt.isoformat(),
                        now_iso,
                        enriched_offer.price,
                        enriched_offer.currency,
                        json.dumps(price_history, ensure_ascii=False),
                        enriched_offer.model_dump_json(),
                    ),
                )
                run_offer_records.append((enriched_offer.offer_id, pos, 1 if is_new else 0, price_delta))

            cur = conn.execute(
                """
                INSERT INTO search_runs (created_at, source_label, request_json, total_fetched, new_count)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    now_iso,
                    source_label,
                    json.dumps(request_data, ensure_ascii=False, default=str),
                    len(enriched),
                    new_count,
                ),
            )
            run_id = int(cur.lastrowid)

            conn.executemany(
                """
                INSERT INTO run_offers (run_id, offer_id, position, is_new, price_delta)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(run_id, oid, pos, is_new_i, delta) for oid, pos, is_new_i, delta in run_offer_records],
            )

        return run_id, enriched, new_count

    def list_runs(self, *, limit: int = 25) -> list[RunSummary]:
        """Return recent saved search runs newest-first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, source_label, request_json, total_fetched, new_count
                FROM search_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            RunSummary(
                run_id=int(r["id"]),
                created_at=datetime.fromisoformat(r["created_at"]),
                source_label=str(r["source_label"]),
                total_fetched=int(r["total_fetched"]),
                new_count=int(r["new_count"]),
                request=json.loads(r["request_json"] or "{}"),
            )
            for r in rows
        ]

    def get_run(self, run_id: int, *, now: datetime | None = None) -> tuple[RunSummary, list[Offer]] | None:
        """Reload a previously saved search run and recompute listing/account ages."""
        with self._connect() as conn:
            run_row = conn.execute(
                """
                SELECT id, created_at, source_label, request_json, total_fetched, new_count
                FROM search_runs
                WHERE id = ?
                """,
                (run_id,),
            ).fetchone()
            if run_row is None:
                return None

            offer_rows = conn.execute(
                """
                SELECT l.offer_json, l.first_seen_at, ro.is_new, ro.price_delta
                FROM run_offers ro
                JOIN listings l ON l.offer_id = ro.offer_id
                WHERE ro.run_id = ?
                ORDER BY ro.position ASC
                """,
                (run_id,),
            ).fetchall()

        summary = RunSummary(
            run_id=int(run_row["id"]),
            created_at=datetime.fromisoformat(run_row["created_at"]),
            source_label=str(run_row["source_label"]),
            total_fetched=int(run_row["total_fetched"]),
            new_count=int(run_row["new_count"]),
            request=json.loads(run_row["request_json"] or "{}"),
        )

        offers: list[Offer] = []
        for row in offer_rows:
            offer = Offer.model_validate_json(row["offer_json"])
            offer = offer.model_copy(
                update={
                    "is_new": bool(row["is_new"]),
                    "first_seen_at": datetime.fromisoformat(row["first_seen_at"]),
                    "price_delta": row["price_delta"],
                }
            )
            offers.append(offer)

        return summary, recalculate_ages(offers, now=now)

    def total_tracked_listings(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM listings").fetchone()
            return int(row["cnt"]) if row else 0
