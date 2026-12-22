"""Warstwa dostepu do SQLite: schemat, synchronizacja playlisty, glosy, ustawienia."""

import functools
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from defaults import INITIAL_RATING
from elo import EloUpdate
from models import PlaylistData, PlaylistItem, Rating, SyncResult
from seeding import position_ratings

_PAIR_SEP = "\t"
_SQL_CHUNK = 400
_START_ORDER_PREFIX = "presorted_start_order:"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS playlists (
    playlist_id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    snapshot_id TEXT,
    last_synced_at TEXT,
    rating_mode TEXT NOT NULL DEFAULT 'default'
);

CREATE TABLE IF NOT EXISTS ratings (
    playlist_id TEXT NOT NULL,
    track_key TEXT NOT NULL,
    track_id TEXT,
    uri TEXT,
    name TEXT NOT NULL DEFAULT '',
    artists TEXT NOT NULL DEFAULT '',
    image_url TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    is_local INTEGER NOT NULL DEFAULT 0,
    rating REAL NOT NULL,
    games INTEGER NOT NULL DEFAULT 0,
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    marked_for_removal INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    PRIMARY KEY (playlist_id, track_key)
);

CREATE INDEX IF NOT EXISTS idx_ratings_active
    ON ratings (playlist_id, active);

CREATE TABLE IF NOT EXISTS playlist_items (
    playlist_id TEXT NOT NULL,
    item_key TEXT NOT NULL,
    position INTEGER NOT NULL,
    track_key TEXT NOT NULL,
    track_id TEXT,
    uri TEXT,
    name TEXT NOT NULL DEFAULT '',
    artists TEXT NOT NULL DEFAULT '',
    image_url TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    is_local INTEGER NOT NULL DEFAULT 0,
    is_duplicate INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (playlist_id, item_key)
);

CREATE INDEX IF NOT EXISTS idx_items_position
    ON playlist_items (playlist_id, position);

CREATE INDEX IF NOT EXISTS idx_items_track
    ON playlist_items (playlist_id, track_key, is_duplicate);

CREATE TABLE IF NOT EXISTS comparisons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    playlist_id TEXT NOT NULL,
    track_a_key TEXT NOT NULL,
    track_b_key TEXT NOT NULL,
    pair_key TEXT NOT NULL,
    winner_key TEXT,
    rating_a_before REAL NOT NULL,
    rating_b_before REAL NOT NULL,
    rating_a_after REAL NOT NULL,
    rating_b_after REAL NOT NULL,
    k_a REAL NOT NULL,
    k_b REAL NOT NULL,
    expected_a REAL NOT NULL,
    expected_b REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comparisons_pair
    ON comparisons (playlist_id, pair_key);

CREATE INDEX IF NOT EXISTS idx_comparisons_created
    ON comparisons (playlist_id, created_at);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_pair(a: str, b: str) -> Tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def make_pair_key(a: str, b: str) -> str:
    left, right = normalize_pair(a, b)
    return f"{left}{_PAIR_SEP}{right}"


def _row_to_rating(row: sqlite3.Row) -> Rating:
    return Rating(
        track_key=row["track_key"],
        track_id=row["track_id"],
        uri=row["uri"],
        name=row["name"],
        artists=row["artists"],
        image_url=row["image_url"],
        duration_ms=int(row["duration_ms"]),
        is_local=bool(row["is_local"]),
        rating=float(row["rating"]),
        games=int(row["games"]),
        wins=int(row["wins"]),
        losses=int(row["losses"]),
        active=bool(row["active"]),
        marked_for_removal=bool(row["marked_for_removal"]),
    )


def _synchronized(method):
    """Serializuje dostep do wspolnego polaczenia SQLite miedzy watkami."""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


class Repository:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        if self.db_path == ":memory:":
            self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        else:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        with self.conn:
            self.conn.executescript(SCHEMA_SQL)
            rating_columns = {
                row["name"] for row in self.conn.execute("PRAGMA table_info(ratings)")
            }
            if "marked_for_removal" not in rating_columns:
                self.conn.execute(
                    "ALTER TABLE ratings ADD COLUMN marked_for_removal "
                    "INTEGER NOT NULL DEFAULT 0"
                )

    # -- lifecycle ---------------------------------------------------------

    @_synchronized
    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Repository":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # -- playlists / sync --------------------------------------------------

    @_synchronized
    def sync_playlist(
        self,
        playlist_id: str,
        name: str,
        items: Sequence[PlaylistItem],
        snapshot_id: Optional[str] = None,
        initial_rating: float = INITIAL_RATING,
        now: Optional[str] = None,
    ) -> SyncResult:
        """Podmienia aktualny sklad playlisty, zachowujac ratingi znanych utworow.

        - Nowe logiczne utwory (primary) dostaja `initial_rating` i 0 gier.
        - Utwory, ktorych nie ma juz na playliscie: active=0 (rating zostaje).
        - Utwory, ktore wracaja po usunieciu: active=1 z zapamietanym ratingiem.
        """
        now = now or utc_now_iso()
        ordered = sorted(items, key=lambda it: it.position)

        item_keys = [it.item_key for it in ordered]
        if len(set(item_keys)) != len(item_keys):
            raise ValueError("Zduplikowany item_key w danych playlisty")

        primary: Dict[str, PlaylistItem] = {}
        for item in ordered:
            primary.setdefault(item.track_key, item)

        with self.conn:
            existing_rows = self.conn.execute(
                "SELECT track_key, active FROM ratings WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchall()
            existing = {row["track_key"]: int(row["active"]) for row in existing_rows}
            previous_active = {key for key, active in existing.items() if active == 1}

            new_keys: List[str] = []
            reactivated_keys: List[str] = []

            for track_key, item in primary.items():
                metadata = (
                    item.track_id,
                    item.uri,
                    item.name,
                    item.artists,
                    item.image_url,
                    int(item.duration_ms),
                    int(item.is_local),
                )
                if track_key in existing:
                    self.conn.execute(
                        """
                        UPDATE ratings
                        SET track_id = ?, uri = ?, name = ?, artists = ?, image_url = ?,
                            duration_ms = ?, is_local = ?, active = 1, last_seen_at = ?
                        WHERE playlist_id = ? AND track_key = ?
                        """,
                        (*metadata, now, playlist_id, track_key),
                    )
                    if existing[track_key] == 0:
                        reactivated_keys.append(track_key)
                else:
                    self.conn.execute(
                        """
                        INSERT INTO ratings (
                            track_key, track_id, uri, name, artists, image_url,
                            duration_ms, is_local, rating, games, wins, losses,
                            active, first_seen_at, last_seen_at, playlist_id
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 1, ?, ?, ?)
                        """,
                        (track_key, *metadata, float(initial_rating), now, now, playlist_id),
                    )
                    new_keys.append(track_key)

            removed_keys = sorted(previous_active - set(primary))
            for track_key in removed_keys:
                self.conn.execute(
                    "UPDATE ratings SET active = 0 WHERE playlist_id = ? AND track_key = ?",
                    (playlist_id, track_key),
                )

            self.conn.execute("DELETE FROM playlist_items WHERE playlist_id = ?", (playlist_id,))
            self.conn.executemany(
                """
                INSERT INTO playlist_items (
                    playlist_id, item_key, position, track_key, track_id, uri,
                    name, artists, image_url, duration_ms, is_local, is_duplicate
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        playlist_id,
                        item.item_key,
                        int(item.position),
                        item.track_key,
                        item.track_id,
                        item.uri,
                        item.name,
                        item.artists,
                        item.image_url,
                        int(item.duration_ms),
                        int(item.is_local),
                        int(item.is_duplicate),
                    )
                    for item in ordered
                ],
            )
            self.conn.execute(
                """
                INSERT INTO playlists (playlist_id, name, snapshot_id, last_synced_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(playlist_id) DO UPDATE SET
                    name = excluded.name,
                    snapshot_id = excluded.snapshot_id,
                    last_synced_at = excluded.last_synced_at
                """,
                (playlist_id, name, snapshot_id, now),
            )

            # F15: kolejnosc startowa trybu presorted jest migawka z chwili
            # rozpoczecia; kolejne synci (np. po publikacji) tylko dopisuja
            # nowe utwory i nie przesuwaja juz zapisanej kolejnosci.
            mode_row = self.conn.execute(
                "SELECT rating_mode FROM playlists WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchone()
            if mode_row is not None and mode_row["rating_mode"] == "presorted":
                current_keys = list(primary)
                stored_order = self._read_start_order(playlist_id)
                if stored_order is None:
                    merged_order = current_keys
                else:
                    seen = set(stored_order)
                    merged_order = list(stored_order)
                    for key in current_keys:
                        if key not in seen:
                            merged_order.append(key)
                            seen.add(key)
                self._write_start_order(playlist_id, merged_order)

        return SyncResult(
            new_keys=tuple(new_keys),
            reactivated_keys=tuple(reactivated_keys),
            removed_keys=tuple(removed_keys),
            active_count=len(primary),
            duplicate_count=sum(1 for item in ordered if item.is_duplicate),
            total_items=len(ordered),
        )

    @_synchronized
    def get_playlist(self, playlist_id: str) -> Optional[Dict[str, Optional[str]]]:
        row = self.conn.execute(
            "SELECT playlist_id, name, snapshot_id, last_synced_at, rating_mode "
            "FROM playlists WHERE playlist_id = ?",
            (playlist_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            "playlist_id": row["playlist_id"],
            "name": row["name"],
            "snapshot_id": row["snapshot_id"],
            "last_synced_at": row["last_synced_at"],
            "rating_mode": row["rating_mode"] or "default",
        }

    @_synchronized
    def get_playlist_items(self, playlist_id: str) -> List[PlaylistItem]:
        rows = self.conn.execute(
            """
            SELECT item_key, position, track_key, track_id, uri, name, artists,
                   image_url, duration_ms, is_local, is_duplicate
            FROM playlist_items
            WHERE playlist_id = ?
            ORDER BY position ASC
            """,
            (playlist_id,),
        ).fetchall()
        return [
            PlaylistItem(
                item_key=row["item_key"],
                position=int(row["position"]),
                track_key=row["track_key"],
                track_id=row["track_id"],
                uri=row["uri"],
                name=row["name"],
                artists=row["artists"],
                image_url=row["image_url"],
                duration_ms=int(row["duration_ms"]),
                is_local=bool(row["is_local"]),
                is_duplicate=bool(row["is_duplicate"]),
            )
            for row in rows
        ]

    # -- ratings -----------------------------------------------------------

    @_synchronized
    def get_active_tracks(self, playlist_id: str) -> List[Rating]:
        rows = self.conn.execute(
            """
            SELECT track_key, track_id, uri, name, artists, image_url, duration_ms,
                   is_local, rating, games, wins, losses, active, marked_for_removal
            FROM ratings
            WHERE playlist_id = ? AND active = 1
            ORDER BY rating DESC, wins DESC, track_key ASC
            """,
            (playlist_id,),
        ).fetchall()
        return [_row_to_rating(row) for row in rows]

    @_synchronized
    def get_ranked_tracks(self, playlist_id: str) -> List[Rating]:
        """Aktywne primary posortowane jak publikacja: ELO, wygrane, pozycja na playliscie.

        Przy rownych ratingach i wygranych zachowana jest pierwotna kolejnosc
        z playlisty (pierwsze wystawienie danego `track_key`).
        """
        rows = self.conn.execute(
            """
            SELECT track_key, track_id, uri, name, artists, image_url, duration_ms,
                   is_local, rating, games, wins, losses, active, marked_for_removal
            FROM ratings
            WHERE playlist_id = ? AND active = 1
            """,
            (playlist_id,),
        ).fetchall()
        ratings = [_row_to_rating(row) for row in rows]
        item_rows = self.conn.execute(
            """
            SELECT track_key, MIN(position) AS first_position
            FROM playlist_items
            WHERE playlist_id = ?
            GROUP BY track_key
            """,
            (playlist_id,),
        ).fetchall()
        positions = {
            row["track_key"]: int(row["first_position"]) for row in item_rows
        }
        missing = 10**9
        ratings.sort(
            key=lambda r: (
                -float(r.rating),
                -int(r.wins),
                positions.get(r.track_key, missing),
                r.track_key,
            )
        )
        return ratings

    @_synchronized
    def get_track_rating(self, playlist_id: str, track_key: str) -> Optional[Rating]:
        row = self.conn.execute(
            """
            SELECT track_key, track_id, uri, name, artists, image_url, duration_ms,
                   is_local, rating, games, wins, losses, active, marked_for_removal
            FROM ratings
            WHERE playlist_id = ? AND track_key = ?
            """,
            (playlist_id, track_key),
        ).fetchone()
        return _row_to_rating(row) if row is not None else None

    # -- comparisons -------------------------------------------------------

    @_synchronized
    def record_vote(
        self,
        playlist_id: str,
        track_a_key: str,
        track_b_key: str,
        winner_key: Optional[str],
        rating_a_before: float,
        rating_b_before: float,
        update: EloUpdate,
        now: Optional[str] = None,
        removal_marks: Optional[Mapping[str, bool]] = None,
    ) -> int:
        """Zapisuje pojedynek i aktualizuje ratingi obu utworow w jednej transakcji."""
        if track_a_key == track_b_key:
            raise ValueError("Nie mozna porownac utworu z samym soba")
        if winner_key is not None and winner_key not in (track_a_key, track_b_key):
            raise ValueError("winner_key musi byc jednym z porownywanych utworow")
        if removal_marks is not None and set(removal_marks) != {
            track_a_key,
            track_b_key,
        }:
            raise ValueError("removal_marks musi zawierac oba porownywane utwory")
        now = now or utc_now_iso()
        a_won = int(winner_key == track_a_key) if winner_key is not None else 0
        b_won = int(winner_key == track_b_key) if winner_key is not None else 0
        a_lost = int(winner_key == track_b_key) if winner_key is not None else 0
        b_lost = int(winner_key == track_a_key) if winner_key is not None else 0
        mark_a = (
            int(bool(removal_marks[track_a_key]))
            if removal_marks is not None
            else None
        )
        mark_b = (
            int(bool(removal_marks[track_b_key]))
            if removal_marks is not None
            else None
        )

        with self.conn:
            cur = self.conn.execute(
                """
                UPDATE ratings
                SET rating = ?, games = games + 1, wins = wins + ?, losses = losses + ?,
                    marked_for_removal = COALESCE(?, marked_for_removal)
                WHERE playlist_id = ? AND track_key = ?
                """,
                (float(update.rating_a), a_won, a_lost, mark_a, playlist_id, track_a_key),
            )
            if cur.rowcount != 1:
                raise KeyError(f"Brak utworu w ratings: {track_a_key}")

            cur = self.conn.execute(
                """
                UPDATE ratings
                SET rating = ?, games = games + 1, wins = wins + ?, losses = losses + ?,
                    marked_for_removal = COALESCE(?, marked_for_removal)
                WHERE playlist_id = ? AND track_key = ?
                """,
                (float(update.rating_b), b_won, b_lost, mark_b, playlist_id, track_b_key),
            )
            if cur.rowcount != 1:
                raise KeyError(f"Brak utworu w ratings: {track_b_key}")

            cur = self.conn.execute(
                """
                INSERT INTO comparisons (
                    playlist_id, track_a_key, track_b_key, pair_key, winner_key,
                    rating_a_before, rating_b_before, rating_a_after, rating_b_after,
                    k_a, k_b, expected_a, expected_b, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    playlist_id,
                    track_a_key,
                    track_b_key,
                    make_pair_key(track_a_key, track_b_key),
                    winner_key,
                    float(rating_a_before),
                    float(rating_b_before),
                    float(update.rating_a),
                    float(update.rating_b),
                    float(update.k_a),
                    float(update.k_b),
                    float(update.expected_a),
                    float(update.expected_b),
                    now,
                ),
            )
            return int(cur.lastrowid)

    @_synchronized
    def get_pair_counts(
        self,
        playlist_id: str,
        pairs: Iterable[Tuple[str, str]],
    ) -> Dict[Tuple[str, str], int]:
        """Zwraca liczbe rozegranych pojedynkow dla podanych par (klucz: para normalna)."""
        normalized_by_key: Dict[str, Tuple[str, str]] = {}
        for a, b in pairs:
            if a == b:
                continue
            normalized = normalize_pair(a, b)
            normalized_by_key[make_pair_key(*normalized)] = normalized

        result: Dict[Tuple[str, str], int] = {}
        keys = list(normalized_by_key)
        for start in range(0, len(keys), _SQL_CHUNK):
            chunk = keys[start:start + _SQL_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            rows = self.conn.execute(
                f"""
                SELECT pair_key, COUNT(*) AS cnt
                FROM comparisons
                WHERE playlist_id = ? AND pair_key IN ({placeholders})
                GROUP BY pair_key
                """,
                [playlist_id, *chunk],
            ).fetchall()
            for row in rows:
                result[normalized_by_key[row["pair_key"]]] = int(row["cnt"])
        return result

    @_synchronized
    def get_comparison_count(self, playlist_id: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM comparisons WHERE playlist_id = ?",
            (playlist_id,),
        ).fetchone()
        return int(row["cnt"])

    # -- reset ratingow / kopie bazy ---------------------------------------

    @_synchronized
    def backup_database(self, backup_dir=None) -> Path:
        """Zapisuje spojna kopie bazy jako `spotify_sort_elo-<timestamp>.db`.

        Domyslnie katalog `backups/` obok pliku bazy (czyli `data/backups/`).
        Zwraca sciezke utworzonego pliku.
        """
        if backup_dir is None:
            if self.db_path == ":memory:":
                raise ValueError(
                    "Kopia bazy w pamięci wymaga podania katalogu docelowego."
                )
            backup_dir = Path(self.db_path).parent / "backups"
        backup_dir = Path(backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = backup_dir / f"spotify_sort_elo-{stamp}.db"
        counter = 2
        while target.exists():
            target = backup_dir / f"spotify_sort_elo-{stamp}-{counter}.db"
            counter += 1
        dest = sqlite3.connect(str(target))
        try:
            self.conn.backup(dest)
        finally:
            dest.close()
        return target

    def _primary_rows_for_reset(self, playlist_id: str):
        rows = self.conn.execute(
            """
            SELECT track_key, track_id, uri, name, artists, image_url,
                   duration_ms, is_local, position
            FROM playlist_items
            WHERE playlist_id = ?
            ORDER BY position ASC, item_key ASC
            """,
            (playlist_id,),
        ).fetchall()
        primaries = {}
        for row in rows:
            primaries.setdefault(row["track_key"], row)
        return list(primaries.values())

    def _recording_mode(self, playlist_id: str) -> str:
        row = self.conn.execute(
            "SELECT rating_mode FROM playlists WHERE playlist_id = ?",
            (playlist_id,),
        ).fetchone()
        if row is not None and row["rating_mode"] == "presorted":
            return "presorted"
        return "default"

    @staticmethod
    def _start_order_setting_key(playlist_id: str) -> str:
        return f"{_START_ORDER_PREFIX}{playlist_id}"

    def _read_start_order(self, playlist_id: str) -> Optional[List[str]]:
        row = self.conn.execute(
            "SELECT value FROM settings WHERE key = ?",
            (self._start_order_setting_key(playlist_id),),
        ).fetchone()
        if row is None:
            return None
        try:
            raw = json.loads(row["value"])
        except (TypeError, ValueError):
            return None
        if not isinstance(raw, list):
            return None
        result: List[str] = []
        seen = set()
        for value in raw:
            key = str(value)
            if key and key not in seen:
                result.append(key)
                seen.add(key)
        return result

    def _write_start_order(self, playlist_id: str, keys: Sequence[str]) -> None:
        value = json.dumps(list(keys), ensure_ascii=False, separators=(",", ":"))
        self.conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (self._start_order_setting_key(playlist_id), value),
        )

    def _delete_start_order(self, playlist_id: str) -> None:
        self.conn.execute(
            "DELETE FROM settings WHERE key = ?",
            (self._start_order_setting_key(playlist_id),),
        )

    def _rebuild_ratings(
        self,
        playlist_id: str,
        rows,
        mode: str,
        initial_rating: float,
        now: str,
    ) -> None:
        ordered_keys = [row["track_key"] for row in rows]
        if mode == "presorted":
            seeds = position_ratings(ordered_keys, initial_rating)
        else:
            value = float(initial_rating)
            seeds = {key: value for key in ordered_keys}

        existing_marks = {
            row["track_key"]: int(row["marked_for_removal"])
            for row in self.conn.execute(
                "SELECT track_key, marked_for_removal FROM ratings WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchall()
        }

        self.conn.execute(
            "DELETE FROM comparisons WHERE playlist_id = ?", (playlist_id,)
        )
        self.conn.execute(
            "DELETE FROM ratings WHERE playlist_id = ?", (playlist_id,)
        )
        for row in rows:
            self.conn.execute(
                """
                INSERT INTO ratings (
                    track_key, track_id, uri, name, artists, image_url,
                    duration_ms, is_local, rating, games, wins, losses,
                    active, marked_for_removal, first_seen_at, last_seen_at, playlist_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 1, ?, ?, ?, ?)
                """,
                (
                    row["track_key"],
                    row["track_id"],
                    row["uri"],
                    row["name"],
                    row["artists"],
                    row["image_url"],
                    int(row["duration_ms"]),
                    int(row["is_local"]),
                    float(seeds[row["track_key"]]),
                    existing_marks.get(row["track_key"], 0),
                    now,
                    now,
                    playlist_id,
                ),
            )

    @_synchronized
    def get_playlist_rating_mode(self, playlist_id: str) -> str:
        """Zwraca zapisany tryb startowy playlisty: 'default' albo 'presorted'."""
        return self._recording_mode(playlist_id)

    @_synchronized
    def get_ranking_start_positions(self, playlist_id: str) -> Dict[str, int]:
        """1-based pozycje startowe aktywnych primary (F15).

        Kolejnosc startowa jest zapisywana przy wejsciu w tryb presorted i przy
        resecie w tym trybie; pozniej jest tylko uzupelniana o nowe utwory.
        Zwracane pozycje sa numerowane wsrod aktualnie aktywnych primary, wiec
        usuniecie utworu nie przesuwa sztucznie pozostalych.
        """
        active_order = [
            row["track_key"] for row in self._primary_rows_for_reset(playlist_id)
        ]
        if not active_order:
            return {}
        stored_order = self._read_start_order(playlist_id)
        if stored_order is None:
            stored_order = active_order
            # Starsza baza bez migawki: pierwszy odczyt utrwala biezaca
            # kolejnosc, zeby publikacja nie zmienila cicho pozycji startowych.
            if self._recording_mode(playlist_id) == "presorted":
                with self.conn:
                    self._write_start_order(playlist_id, active_order)
        active_set = set(active_order)
        ordered_active: List[str] = []
        seen = set()
        for key in stored_order:
            if key in active_set and key not in seen:
                ordered_active.append(key)
                seen.add(key)
        for key in active_order:
            if key not in seen:
                ordered_active.append(key)
                seen.add(key)
        return {key: position for position, key in enumerate(ordered_active, start=1)}

    @_synchronized
    def initialize_playlist_ratings(
        self,
        playlist_id: str,
        presorted: bool,
        initial_rating: float = INITIAL_RATING,
    ) -> int:
        """Ustawia startowe ratingi swiezo wybranej playlisty (F9/F11).

        Dozwolone tylko, gdy playlista nie ma historii porownan. Zapisuje tryb
        startowy (`rating_mode`) i odtwarza ratingi primary z `playlist_items`:
        `presorted=True` -> seed z pozycji (F9), `False` -> `initial_rating`.
        """
        now = utc_now_iso()
        with self.conn:
            count_row = self.conn.execute(
                "SELECT COUNT(*) AS cnt FROM comparisons WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchone()
            if int(count_row["cnt"]) > 0:
                raise ValueError(
                    "Playlista ma historie porownan - nie mozna nadpisac ratingow startowych."
                )
            rows = self._primary_rows_for_reset(playlist_id)
            mode = "presorted" if presorted else "default"
            cur = self.conn.execute(
                "UPDATE playlists SET rating_mode = ? WHERE playlist_id = ?",
                (mode, playlist_id),
            )
            if cur.rowcount != 1:
                raise KeyError(f"Brak playlisty w bazie: {playlist_id}")
            self._rebuild_ratings(
                playlist_id, rows, mode, float(initial_rating), now
            )
            keys = [row["track_key"] for row in rows]
            if mode == "presorted":
                self._write_start_order(playlist_id, keys)
            else:
                self._delete_start_order(playlist_id)
        return len(rows)

    @_synchronized
    def reset_ratings(
        self, playlist_id: str, initial_rating: float = INITIAL_RATING
    ) -> int:
        """Calkowity reset ratingow i historii porownan jednej playlisty.

        W jednej transakcji: czysci `comparisons` i `ratings` dla `playlist_id`,
        po czym odtwarza ratingi wylacznie dla aktualnie zapisanych primary
        (`playlist_items`) wg zapisanego trybu startowego: `presorted` -> seed
        z aktualnej kolejnosci (F9), `default` -> `initial_rating`.
        Nie rusza innych playlist, `playlist_items`, trybu ani innych ustawien
        (w trybie presorted odswieza tylko migawke kolejnosci startowej F15).
        Zwraca liczbe aktywnych utworow (primary) po resecie.
        """
        now = utc_now_iso()
        with self.conn:
            mode = self._recording_mode(playlist_id)
            rows = self._primary_rows_for_reset(playlist_id)
            self._rebuild_ratings(
                playlist_id, rows, mode, float(initial_rating), now
            )
            if mode == "presorted":
                self._write_start_order(
                    playlist_id, [row["track_key"] for row in rows]
                )
        return len(rows)

    @_synchronized
    def reset_removal_marks(self, playlist_id: str) -> int:
        """Czysci oznaczenia do usuniecia wylacznie dla wskazanej playlisty."""
        with self.conn:
            cur = self.conn.execute(
                """
                UPDATE ratings
                SET marked_for_removal = 0
                WHERE playlist_id = ? AND marked_for_removal = 1
                """,
                (playlist_id,),
            )
        return int(cur.rowcount)

    # -- settings ----------------------------------------------------------

    @_synchronized
    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row is not None else default

    @_synchronized
    def set_setting(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    @_synchronized
    def delete_setting(self, key: str) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM settings WHERE key = ?", (key,))

    @_synchronized
    def get_last_device_id(self) -> Optional[str]:
        return self.get_setting("last_device_id")

    @_synchronized
    def set_last_device_id(self, device_id: str) -> None:
        self.set_setting("last_device_id", device_id)

    # -- wybor playlisty (F11) ---------------------------------------------

    @_synchronized
    def get_last_playlist_id(self) -> Optional[str]:
        value = self.get_setting("last_playlist_id")
        return value or None

    @_synchronized
    def set_last_playlist_id(self, playlist_id: str) -> None:
        self.set_setting("last_playlist_id", playlist_id)

    @_synchronized
    def get_auto_open_playlist_id(self) -> Optional[str]:
        value = self.get_setting("auto_open_playlist_id")
        return value or None

    @_synchronized
    def set_auto_open_playlist_id(self, playlist_id: Optional[str]) -> None:
        if playlist_id:
            self.set_setting("auto_open_playlist_id", playlist_id)
        else:
            self.delete_setting("auto_open_playlist_id")
