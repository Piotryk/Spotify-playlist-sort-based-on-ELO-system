import random
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from elo import EloConfig, update_ratings
from models import PlaylistItem
from repository import Repository
from sorter import RestartResult, SortSession


def make_item(
    position,
    track_key,
    track_id=None,
    name=None,
    uri=None,
    artists="Artysta",
    image_url=None,
    duration_ms=180000,
    is_local=False,
    is_duplicate=False,
    occurrence=1,
):
    return PlaylistItem(
        item_key=f"{track_key}#{occurrence}",
        position=position,
        track_key=track_key,
        track_id=track_id,
        uri=uri if uri is not None else f"spotify:track:{track_id}" if track_id else None,
        name=name or f"Song {track_key}",
        artists=artists,
        image_url=image_url,
        duration_ms=duration_ms,
        is_local=is_local,
        is_duplicate=is_duplicate,
    )


def track_items(keys):
    return [make_item(i, key, key) for i, key in enumerate(keys)]


def cast_vote(repo, playlist_id, a, b, winner, config=None):
    config = config or EloConfig()
    ta = repo.get_track_rating(playlist_id, a)
    tb = repo.get_track_rating(playlist_id, b)
    update = update_ratings(
        ta.rating, ta.games, tb.rating, tb.games, winner == a, config
    )
    return repo.record_vote(playlist_id, a, b, winner, ta.rating, tb.rating, update)


class _FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 20, 12, 34, 56, tzinfo=tz)


class RepositoryResetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.db"
        self.repo = Repository(self.db_path)
        self.addCleanup(self._close_repo)

    def _close_repo(self):
        try:
            self.repo.close()
        except Exception:
            pass

    # -- reset_ratings -----------------------------------------------------

    def test_reset_only_target_playlist_and_preserve_meta_settings_items(self):
        local = make_item(
            4,
            "local:spotify:local:Artist:Album:Local:180",
            track_id=None,
            uri="spotify:local:Artist:Album:Local:180",
            name="Local Title",
            artists="Local Artist",
            image_url=None,
            duration_ms=180000,
            is_local=True,
        )
        self.repo.sync_playlist(
            "PL1",
            "Testy",
            [
                make_item(0, "A", "A"),
                make_item(1, "B", "B"),
                make_item(2, "A", "A", occurrence=2, is_duplicate=True),
                make_item(3, "C", "C"),
                local,
            ],
            snapshot_id="SNAP1",
        )
        self.repo.sync_playlist("PL2", "Inna", track_items(["A", "B"]), snapshot_id="SNAP2")
        self.repo.set_last_device_id("device-123")
        self.repo.set_setting("theme", "dark")

        cast_vote(self.repo, "PL1", "A", "B", "A")
        cast_vote(self.repo, "PL1", "A", "B", "B")
        cast_vote(self.repo, "PL1", "A", "C", "A")
        cast_vote(self.repo, "PL2", "A", "B", "A")

        meta_before = self.repo.get_playlist("PL1")
        items_before = self.repo.get_playlist_items("PL1")
        pl2_before = {
            t.track_key: (t.rating, t.games, t.wins, t.losses)
            for t in self.repo.get_active_tracks("PL2")
        }
        device_before = self.repo.get_last_device_id()

        count = self.repo.reset_ratings("PL1", initial_rating=1500.0)

        self.assertEqual(count, 4)  # A, B, C i local (duplikat A zwiniety)
        self.assertEqual(self.repo.get_comparison_count("PL1"), 0)
        active = self.repo.get_active_tracks("PL1")
        self.assertEqual({t.track_key for t in active}, {"A", "B", "C", local.track_key})
        for track in active:
            self.assertEqual(track.rating, 1500.0)
            self.assertEqual((track.games, track.wins, track.losses), (0, 0, 0))
            self.assertTrue(track.active)
        by_key = {t.track_key: t for t in active}
        self.assertTrue(by_key[local.track_key].is_local)
        self.assertEqual(by_key[local.track_key].uri, local.uri)
        self.assertIsNone(by_key[local.track_key].image_url)
        self.assertEqual(by_key["A"].name, "Song A")

        # Brak pozostalych wierszy w ratings dla PL1 (np. nieaktywnych).
        raw_count = self.repo.conn.execute(
            "SELECT COUNT(*) AS cnt FROM ratings WHERE playlist_id = 'PL1'"
        ).fetchone()["cnt"]
        self.assertEqual(raw_count, 4)

        # Inna playlista, metadane, pozycje i settings nietkniete.
        self.assertEqual(self.repo.get_comparison_count("PL2"), 1)
        pl2_after = {
            t.track_key: (t.rating, t.games, t.wins, t.losses)
            for t in self.repo.get_active_tracks("PL2")
        }
        self.assertEqual(pl2_after, pl2_before)
        self.assertEqual(self.repo.get_playlist("PL1"), meta_before)
        self.assertEqual(self.repo.get_playlist_items("PL1"), items_before)
        self.assertEqual(self.repo.get_last_device_id(), device_before)
        self.assertEqual(self.repo.get_setting("theme"), "dark")

        # Po resecie mozna normalnie glosowac od 1500.
        cast_vote(self.repo, "PL1", "A", "B", "A")
        a = self.repo.get_track_rating("PL1", "A")
        b = self.repo.get_track_rating("PL1", "B")
        self.assertAlmostEqual(a.rating, 1520.0)
        self.assertAlmostEqual(b.rating, 1480.0)
        self.assertEqual((a.games, a.wins, a.losses), (1, 1, 0))
        self.assertEqual((b.games, b.wins, b.losses), (1, 0, 1))
        self.assertEqual(self.repo.get_comparison_count("PL1"), 1)

    def test_reset_unknown_playlist_is_noop(self):
        self.repo.sync_playlist("PL1", "Testy", track_items(["A", "B"]))
        cast_vote(self.repo, "PL1", "A", "B", "A")
        self.assertEqual(self.repo.reset_ratings("NOPE"), 0)
        self.assertEqual(self.repo.get_comparison_count("PL1"), 1)
        self.assertAlmostEqual(self.repo.get_track_rating("PL1", "A").rating, 1520.0)

    def test_reset_uses_custom_initial_rating_and_drops_removed_tracks(self):
        self.repo.sync_playlist("PL", "Testy", track_items(["A", "B"]))
        cast_vote(self.repo, "PL", "A", "B", "A")
        # A znika z playlisty, B zostaje, dochodzi NEW.
        self.repo.sync_playlist("PL", "Testy", track_items(["B", "NEW"]))
        self.assertFalse(self.repo.get_track_rating("PL", "A").active)

        count = self.repo.reset_ratings("PL", initial_rating=1200.0)

        self.assertEqual(count, 2)
        active = {t.track_key: t for t in self.repo.get_active_tracks("PL")}
        self.assertEqual(set(active), {"B", "NEW"})
        for track in active.values():
            self.assertEqual(track.rating, 1200.0)
            self.assertEqual((track.games, track.wins, track.losses), (0, 0, 0))
        raw_keys = {
            row["track_key"]
            for row in self.repo.conn.execute(
                "SELECT track_key FROM ratings WHERE playlist_id = 'PL'"
            )
        }
        self.assertEqual(raw_keys, {"B", "NEW"})

    def test_reset_reactivates_only_items_present_in_playlist_items(self):
        # Po resecie usuniety wczesniej utwor nie wraca (nie ma go w playlist_items).
        self.repo.sync_playlist("PL", "Testy", track_items(["A", "B"]))
        self.repo.sync_playlist("PL", "Testy", track_items(["B"]))
        count = self.repo.reset_ratings("PL")
        self.assertEqual(count, 1)
        self.assertEqual(
            {t.track_key for t in self.repo.get_active_tracks("PL")}, {"B"}
        )

    # -- backup_database ---------------------------------------------------

    def test_backup_default_dir_contents_and_name(self):
        self.repo.sync_playlist("PL", "Testy", track_items(["A", "B"]))
        cast_vote(self.repo, "PL", "A", "B", "A")
        self.repo.set_last_device_id("dev-1")

        backup_path = self.repo.backup_database()

        self.assertEqual(backup_path.parent, self.db_path.parent / "backups")
        self.assertTrue(backup_path.exists())
        self.assertRegex(
            backup_path.name, r"^spotify_sort_elo-\d{8}-\d{6}\.db$"
        )
        conn = sqlite3.connect(str(backup_path))
        try:
            conn.row_factory = sqlite3.Row
            self.assertEqual(
                conn.execute("SELECT COUNT(*) AS cnt FROM comparisons").fetchone()["cnt"], 1
            )
            row = conn.execute(
                "SELECT rating, games, wins FROM ratings WHERE playlist_id='PL' AND track_key='A'"
            ).fetchone()
            self.assertAlmostEqual(row["rating"], 1520.0)
            self.assertEqual((row["games"], row["wins"]), (1, 1))
            device = conn.execute(
                "SELECT value FROM settings WHERE key='last_device_id'"
            ).fetchone()
            self.assertEqual(device["value"], "dev-1")
        finally:
            conn.close()

    def test_backup_timestamp_collision_and_custom_dir(self):
        custom_dir = Path(self.tmp.name) / "nested" / "copies"
        with mock.patch("repository.datetime", _FixedDateTime):
            first = self.repo.backup_database(custom_dir)
            second = self.repo.backup_database(custom_dir)
        self.assertEqual(first.name, "spotify_sort_elo-20261220-123456.db")
        self.assertEqual(second.name, "spotify_sort_elo-20261220-123456-2.db")
        self.assertEqual(first.parent, custom_dir)
        self.assertTrue(first.exists())
        self.assertTrue(second.exists())
        self.assertNotEqual(first, second)

    def test_backup_in_memory_requires_directory(self):
        memory_repo = Repository(":memory:")
        self.addCleanup(memory_repo.close)
        memory_repo.sync_playlist("PL", "Testy", track_items(["A", "B"]))
        cast_vote(memory_repo, "PL", "A", "B", "B")
        with self.assertRaises(ValueError):
            memory_repo.backup_database()
        backup_dir = Path(self.tmp.name) / "mem_backups"
        path = memory_repo.backup_database(backup_dir)
        self.assertEqual(path.parent, backup_dir)
        self.assertTrue(path.exists())
        conn = sqlite3.connect(str(path))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM comparisons").fetchone()[0], 1
            )
        finally:
            conn.close()


class SessionRestartTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.db"
        self.repo = Repository(self.db_path)
        self.addCleanup(self._close_repo)
        self.playlist = "PL_TEST"
        self.elo_config = EloConfig(min_games=5)
        self.backups = Path(self.tmp.name) / "backups"

    def _close_repo(self):
        try:
            self.repo.close()
        except Exception:
            pass

    def sync(self, items, playlist_id=None):
        return self.repo.sync_playlist(
            playlist_id or self.playlist,
            name="Testy eloooooo",
            items=items,
            snapshot_id="SNAP",
            initial_rating=self.elo_config.initial_rating,
        )

    def make_session(self, seed=42, elo_config=None, playlist_id=None):
        return SortSession(
            self.repo,
            playlist_id or self.playlist,
            elo_config=elo_config or self.elo_config,
            rng=random.Random(seed),
        )

    def test_restart_backs_up_resets_everything_and_picks_fresh_pair(self):
        self.sync(track_items(["A", "B", "C", "D", "E"]))
        session = self.make_session(seed=1)
        pick = random.Random(99)
        votes = 0
        while not session.progress.ready and votes < 200:
            session.record_vote(pick.choice(["left", "right"]))
            votes += 1
        self.assertTrue(session.progress.ready)
        self.repo.set_last_device_id("dev-keep")
        before = {
            t.track_key: (t.rating, t.games, t.wins, t.losses)
            for t in self.repo.get_active_tracks(self.playlist)
        }
        comparisons_before = self.repo.get_comparison_count(self.playlist)
        self.assertGreater(comparisons_before, 0)

        result = session.restart(backup_dir=self.backups)

        self.assertIsInstance(result, RestartResult)
        self.assertEqual(result.track_count, 5)
        self.assertTrue(result.backup_path.exists())
        self.assertEqual(result.backup_path.parent, self.backups)
        self.assertRegex(
            result.backup_path.name, r"^spotify_sort_elo-\d{8}-\d{6}\.db$"
        )

        # Kopia zawiera stan sprzed resetu.
        conn = sqlite3.connect(str(result.backup_path))
        try:
            conn.row_factory = sqlite3.Row
            self.assertEqual(
                conn.execute("SELECT COUNT(*) AS cnt FROM comparisons").fetchone()["cnt"],
                comparisons_before,
            )
            for row in conn.execute(
                "SELECT track_key, rating, games, wins, losses FROM ratings "
                "WHERE playlist_id = ? AND active = 1",
                (self.playlist,),
            ):
                self.assertEqual(
                    (row["rating"], row["games"], row["wins"], row["losses"]),
                    before[row["track_key"]],
                )
        finally:
            conn.close()

        # Stan po resecie.
        self.assertEqual(self.repo.get_comparison_count(self.playlist), 0)
        after = self.repo.get_active_tracks(self.playlist)
        self.assertEqual(len(after), 5)
        for track in after:
            self.assertEqual(track.rating, 1500.0)
            self.assertEqual((track.games, track.wins, track.losses), (0, 0, 0))
        self.assertEqual(
            session.progress,
            type(session.progress)(5, 0, 5, 0, 0, 0.0, False),
        )
        self.assertIs(session.progress, result.progress)
        self.assertIsNotNone(session.left)
        self.assertIsNotNone(session.right)
        self.assertNotEqual(session.left.track_key, session.right.track_key)
        self.assertIn(session.left.track_key, {t.track_key for t in after})
        self.assertIn(session.right.track_key, {t.track_key for t in after})
        self.assertEqual(self.repo.get_last_device_id(), "dev-keep")

        # Po resecie pierwszy glos liczy ELO od 1500.
        vote = session.record_vote("left")
        self.assertAlmostEqual(vote.winner_rating_before, 1500.0)
        self.assertAlmostEqual(vote.winner_rating_after, 1520.0)
        self.assertAlmostEqual(vote.loser_rating_before, 1500.0)
        self.assertAlmostEqual(vote.loser_rating_after, 1480.0)
        self.assertEqual(vote.progress.votes, 1)
        self.assertEqual(self.repo.get_comparison_count(self.playlist), 1)

    def test_restart_default_backup_dir_next_to_database(self):
        self.sync(track_items(["A", "B", "C"]))
        session = self.make_session()
        session.record_vote("left")
        result = session.restart()
        self.assertEqual(result.backup_path.parent, self.db_path.parent / "backups")
        self.assertTrue(result.backup_path.exists())
        self.assertEqual(self.repo.get_comparison_count(self.playlist), 0)

    def test_restart_honors_initial_rating_and_keeps_duplicate_and_local_items(self):
        local = make_item(
            3,
            "local:spotify:local:A:B:C:90",
            track_id=None,
            uri="spotify:local:A:B:C:90",
            name="Local",
            is_local=True,
        )
        self.sync(
            [
                make_item(0, "A", "A"),
                make_item(1, "B", "B"),
                make_item(2, "A", "A", occurrence=2, is_duplicate=True),
                local,
            ]
        )
        cfg = EloConfig(initial_rating=1200.0, min_games=2)
        session = self.make_session(elo_config=cfg)
        session.record_vote("left")
        session.record_vote("right")
        items_before = self.repo.get_playlist_items(self.playlist)
        self.sync_other = self.sync(track_items(["X", "Y"]), playlist_id="OTHER")
        cast_vote(self.repo, "OTHER", "X", "Y", "X")
        other_before = {
            t.track_key: (t.rating, t.games)
            for t in self.repo.get_active_tracks("OTHER")
        }

        result = session.restart(backup_dir=self.backups)

        self.assertEqual(result.track_count, 3)  # A, B, local
        active = {t.track_key: t for t in self.repo.get_active_tracks(self.playlist)}
        self.assertEqual(set(active), {"A", "B", local.track_key})
        for track in active.values():
            self.assertEqual(track.rating, 1200.0)
            self.assertEqual(track.games, 0)
        self.assertTrue(active[local.track_key].is_local)
        self.assertEqual(self.repo.get_playlist_items(self.playlist), items_before)
        self.assertEqual(
            {t.track_key: (t.rating, t.games) for t in self.repo.get_active_tracks("OTHER")},
            other_before,
        )
        self.assertEqual(self.repo.get_comparison_count("OTHER"), 1)
        self.assertEqual(session.progress.votes, 0)
        self.assertFalse(session.progress.ready)

    def test_restart_reapplies_presorted_seed_and_reports_mode(self):
        self.sync([make_item(i, key, key) for i, key in enumerate(["A", "B", "C", "D"])])
        self.repo.initialize_playlist_ratings(self.playlist, presorted=True)
        session = self.make_session(seed=3)
        self.assertEqual(
            {t.track_key: t.rating for t in session.repo.get_active_tracks(self.playlist)},
            {"A": 1502.0, "B": 1501.0, "C": 1500.0, "D": 1499.0},
        )
        session.record_vote("left")
        result = session.restart(backup_dir=self.backups)
        self.assertEqual(result.rating_mode, "presorted")
        self.assertEqual(result.track_count, 4)
        after = {
            t.track_key: t.rating for t in self.repo.get_active_tracks(self.playlist)
        }
        self.assertEqual(after, {"A": 1502.0, "B": 1501.0, "C": 1500.0, "D": 1499.0})
        self.assertEqual(self.repo.get_playlist_rating_mode(self.playlist), "presorted")
        self.assertEqual(self.repo.get_comparison_count(self.playlist), 0)
        self.assertEqual(session.progress.votes, 0)

    def test_restart_default_mode_reports_default(self):
        self.sync(track_items(["A", "B", "C"]))
        session = self.make_session()
        result = session.restart(backup_dir=self.backups)
        self.assertEqual(result.rating_mode, "default")
        for track in self.repo.get_active_tracks(self.playlist):
            self.assertEqual(track.rating, 1500.0)

    def test_restart_single_track_playlist_has_no_pair(self):
        self.sync(track_items(["ONLY"]))
        session = self.make_session()
        result = session.restart(backup_dir=self.backups)
        self.assertEqual(result.track_count, 1)
        self.assertIsNone(session.left)
        self.assertIsNone(session.right)
        self.assertEqual(session.progress.active_count, 1)
        self.assertEqual(session.progress.percent, 0.0)
        self.assertFalse(session.progress.ready)

    def test_restart_failure_keeps_state(self):
        self.sync(track_items(["A", "B"]))
        session = self.make_session()
        session.record_vote("left")
        before = {
            t.track_key: (t.rating, t.games)
            for t in self.repo.get_active_tracks(self.playlist)
        }
        # Katalog kopii wskazuje na plik — backup nie moze powstac.
        blocker = Path(self.tmp.name) / "blocker"
        blocker.write_text("x", encoding="utf-8")
        with self.assertRaises(OSError):
            session.restart(backup_dir=blocker)
        after = {
            t.track_key: (t.rating, t.games)
            for t in self.repo.get_active_tracks(self.playlist)
        }
        self.assertEqual(after, before)
        self.assertEqual(self.repo.get_comparison_count(self.playlist), 1)


if __name__ == "__main__":
    unittest.main()
