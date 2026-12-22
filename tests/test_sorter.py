import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from elo import EloConfig
from matcher import (
    MATCHMAKING_METHODS,
    MINI_TOURNAMENT_METHOD,
    MatchmakingMethod,
)
from models import PlaylistItem
from repository import Repository
from sorter import SortSession


def make_items(keys):
    items = []
    for position, key in enumerate(keys):
        items.append(
            PlaylistItem(
                item_key=f"{key}#1",
                position=position,
                track_key=key,
                track_id=key,
                uri=f"spotify:track:{key}",
                name=f"Song {key}",
                artists="Artysta",
                image_url=None,
                duration_ms=180000,
                is_local=False,
                is_duplicate=False,
            )
        )
    return items


class SorterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.db"
        self.repo = Repository(self.db_path)
        self.addCleanup(self._close_repo)
        self.playlist = "PL_TEST"
        self.elo_config = EloConfig(min_games=5)

    def _close_repo(self):
        try:
            self.repo.close()
        except Exception:
            pass

    def sync(self, keys, name="Testy eloooooo"):
        return self.repo.sync_playlist(
            self.playlist,
            name=name,
            items=make_items(keys),
            initial_rating=self.elo_config.initial_rating,
        )

    def make_session(self, seed=42, matchmaking_method=None):
        return SortSession(
            self.repo,
            self.playlist,
            elo_config=self.elo_config,
            rng=random.Random(seed),
            **(
                {"matchmaking_method": matchmaking_method}
                if matchmaking_method is not None
                else {}
            ),
        )

    def test_initial_state(self):
        self.sync(["A", "B", "C", "D", "E"])
        session = self.make_session()
        self.assertIsNotNone(session.left)
        self.assertIsNotNone(session.right)
        self.assertNotEqual(session.left.track_key, session.right.track_key)
        self.assertEqual(session.progress.active_count, 5)
        self.assertEqual(session.progress.votes, 0)
        self.assertEqual(session.progress.games_floor, 0)
        self.assertEqual(session.progress.ready_count, 0)
        self.assertFalse(session.progress.ready)
        self.assertEqual(session.progress.percent, 0.0)

    def test_refresh_current_pair_uses_fresh_tracks_without_changing_pair(self):
        self.sync(["A", "B", "C", "D"])
        with self.repo.conn:
            self.repo.conn.execute(
                "UPDATE ratings SET marked_for_removal = 1 WHERE playlist_id = ?",
                (self.playlist,),
            )
        session = self.make_session()
        current_keys = (session.left.track_key, session.right.track_key)
        previous_left, previous_right = session.left, session.right

        self.repo.reset_removal_marks(self.playlist)
        session.refresh_current_pair()

        self.assertEqual(
            (session.left.track_key, session.right.track_key), current_keys
        )
        self.assertIsNot(session.left, previous_left)
        self.assertIsNot(session.right, previous_right)
        self.assertFalse(session.left.marked_for_removal)
        self.assertFalse(session.right.marked_for_removal)
        self.assertTrue(
            all(not track.marked_for_removal for track in session._tracks)
        )

    def test_switching_matchmaking_method_keeps_pair_until_next_vote(self):
        self.sync(["A", "B", "C", "D"])

        calls = []
        with patch.dict(MATCHMAKING_METHODS, {}):
            session = self.make_session()
            current_pair = (session.left.track_key, session.right.track_key)
            next_pair = tuple(
                key for key in ("A", "B", "C", "D") if key not in current_pair
            )

            def fixed_pair(_candidates, **_kwargs):
                calls.append(True)
                return next_pair

            method = MatchmakingMethod("fixed", "Para testowa", fixed_pair)
            MATCHMAKING_METHODS["fixed"] = method

            self.assertTrue(session.set_matchmaking_method("fixed"))
            self.assertEqual(
                (session.left.track_key, session.right.track_key), current_pair
            )
            self.assertEqual(calls, [])

            session.record_vote("draw")

        self.assertEqual(session.matchmaking_method, "fixed")
        self.assertEqual(calls, [True])
        self.assertEqual((session.left.track_key, session.right.track_key), next_pair)

    def test_mini_tournament_rotates_after_configured_number_of_votes(self):
        self.sync(["A", "B", "C", "D"])

        with patch("matcher.MINI_TOURNAMENT_TRACK_COUNT", 2), patch(
            "matcher.MINI_TOURNAMENT_GAMES", 1
        ):
            session = self.make_session(
                seed=1, matchmaking_method=MINI_TOURNAMENT_METHOD
            )
            first_tournament = session._matchmaking_state.tournament_track_keys

            session.record_vote("draw")

            second_tournament = session._matchmaking_state.tournament_track_keys

        self.assertNotEqual(first_tournament, second_tournament)
        self.assertEqual(session._matchmaking_state.tournament_games_played, 0)
        self.assertEqual(len(second_tournament), 2)

    def test_vote_updates_elo_and_selects_new_pair(self):
        self.sync(["A", "B", "C", "D", "E"])
        session = self.make_session()
        played = {session.left.track_key, session.right.track_key}
        winner_key = session.left.track_key
        loser_key = session.right.track_key
        winner_name = session.left.name

        result = session.record_vote("left")

        self.assertEqual(result.winner_side, "left")
        self.assertEqual(result.winner_key, winner_key)
        self.assertEqual(result.loser_key, loser_key)
        self.assertEqual(result.winner_name, winner_name)
        self.assertNotEqual(result.loser_name, winner_name)
        self.assertTrue(result.loser_name)
        self.assertAlmostEqual(result.winner_rating_before, 1500.0)
        self.assertAlmostEqual(result.winner_rating_after, 1520.0)
        self.assertAlmostEqual(result.loser_rating_before, 1500.0)
        self.assertAlmostEqual(result.loser_rating_after, 1480.0)
        self.assertEqual(result.progress.votes, 1)
        self.assertEqual(result.progress.active_count, 5)
        self.assertFalse(result.progress.ready)
        self.assertIsNotNone(result.left)
        self.assertIsNotNone(result.right)
        next_pair = {result.left.track_key, result.right.track_key}
        self.assertNotEqual(next_pair, played)

        stored = {t.track_key: t for t in self.repo.get_active_tracks(self.playlist)}
        self.assertAlmostEqual(stored[winner_key].rating, 1520.0)
        self.assertEqual(stored[winner_key].games, 1)
        self.assertEqual(stored[winner_key].wins, 1)
        other_key = next(k for k in played if k != winner_key)
        self.assertAlmostEqual(stored[other_key].rating, 1480.0)
        self.assertEqual(stored[other_key].losses, 1)
        self.assertEqual(self.repo.get_comparison_count(self.playlist), 1)

    def test_draw_updates_current_pair_and_progress(self):
        self.sync(["A", "B", "C", "D", "E"])
        session = self.make_session()
        left, right = session.left, session.right
        played = {left.track_key, right.track_key}

        result = session.record_vote("draw")

        self.assertTrue(result.is_draw)
        self.assertEqual(result.winner_side, "draw")
        self.assertIsNone(result.winner_key)
        self.assertIsNone(result.loser_key)
        self.assertEqual(result.progress.votes, 1)
        self.assertAlmostEqual(result.progress.percent, 8.0)
        stored = {t.track_key: t for t in self.repo.get_active_tracks(self.playlist)}
        self.assertEqual((stored[left.track_key].games, stored[left.track_key].wins, stored[left.track_key].losses), (1, 0, 0))
        self.assertEqual((stored[right.track_key].games, stored[right.track_key].wins, stored[right.track_key].losses), (1, 0, 0))
        self.assertNotEqual(
            {result.left.track_key, result.right.track_key}, played
        )

    def test_runs_to_ready_then_allows_more_and_resumes(self):
        self.sync(["A", "B", "C", "D", "E"])
        session = self.make_session(seed=1)
        pick = random.Random(99)

        votes = 0
        while not session.progress.ready and votes < 200:
            session.record_vote(pick.choice(["left", "right"]))
            votes += 1

        self.assertTrue(session.progress.ready)
        self.assertEqual(session.progress.percent, 100.0)
        self.assertEqual(session.progress.ready_count, 5)
        self.assertGreaterEqual(session.progress.votes, 13)
        self.assertLess(session.progress.votes, 200)

        tracks = self.repo.get_active_tracks(self.playlist)
        self.assertTrue(all(t.games >= 5 for t in tracks))
        self.assertEqual(sum(t.games for t in tracks), 2 * session.progress.votes)
        self.assertEqual(sum(t.wins for t in tracks), session.progress.votes)
        self.assertEqual(sum(t.losses for t in tracks), session.progress.votes)

        # Po osiagnieciu progu nadal mozna porownywac.
        votes_before = session.progress.votes
        for _ in range(5):
            self.assertIsNotNone(session.left)
            self.assertIsNotNone(session.right)
            session.record_vote(pick.choice(["left", "right"]))
        self.assertEqual(session.progress.votes, votes_before + 5)
        self.assertTrue(session.progress.ready)

        snapshot = {
            t.track_key: (t.rating, t.games, t.wins, t.losses)
            for t in self.repo.get_active_tracks(self.playlist)
        }
        votes_snapshot = session.progress.votes
        votes_floor = session.progress.games_floor

        # Zamkniecie i ponowne otwarcie bazy wznawia sesje.
        self.repo.close()
        self.repo = Repository(self.db_path)
        resumed = self.make_session(seed=7)
        self.assertEqual(resumed.progress.votes, votes_snapshot)
        self.assertTrue(resumed.progress.ready)
        self.assertEqual(resumed.progress.games_floor, votes_floor)
        self.assertIsNotNone(resumed.left)
        self.assertIsNotNone(resumed.right)
        resumed_snapshot = {
            t.track_key: (t.rating, t.games, t.wins, t.losses)
            for t in self.repo.get_active_tracks(self.playlist)
        }
        self.assertEqual(resumed_snapshot, snapshot)

    def test_new_track_after_sync_gets_initial_rating_and_enters_pool(self):
        self.sync(["A", "B", "C"])
        session = self.make_session()
        for _ in range(4):
            session.record_vote("left")

        result = self.sync(["A", "B", "C", "NEW"])
        self.assertEqual(result.new_keys, ("NEW",))
        new_rating = self.repo.get_track_rating(self.playlist, "NEW")
        self.assertEqual(new_rating.rating, 1500.0)
        self.assertEqual(new_rating.games, 0)

        votes_before = self.repo.get_comparison_count(self.playlist)
        session.reload()
        self.assertEqual(session.progress.active_count, 4)
        self.assertEqual(session.progress.votes, votes_before)
        self.assertIn("NEW", {session.left.track_key, session.right.track_key})

    def test_removed_track_is_not_used_after_sync(self):
        self.sync(["A", "B", "C"])
        session = self.make_session()
        first_pair = {session.left.track_key, session.right.track_key}
        removed_key = next(iter(first_pair))
        remaining = [k for k in ["A", "B", "C"] if k != removed_key]
        self.sync(remaining + ["D"])
        session.reload()
        self.assertEqual(session.progress.active_count, 3)
        keys = {t.track_key for t in self.repo.get_active_tracks(self.playlist)}
        self.assertNotIn(removed_key, keys)
        pair = {session.left.track_key, session.right.track_key}
        self.assertNotIn(removed_key, pair)

    def test_single_track_playlist_has_no_pair(self):
        self.sync(["ONLY"])
        session = self.make_session()
        self.assertIsNone(session.left)
        self.assertIsNone(session.right)
        self.assertEqual(session.progress.active_count, 1)
        self.assertFalse(session.progress.ready)
        with self.assertRaises(RuntimeError):
            session.record_vote("left")

    def test_duplicate_items_only_primary_participates(self):
        items = [
            PlaylistItem(
                item_key="T1#1",
                position=0,
                track_key="T1",
                track_id="T1",
                uri="spotify:track:T1",
                name="Song T1",
                artists="Artysta",
                image_url=None,
                duration_ms=1000,
                is_local=False,
                is_duplicate=False,
            ),
            PlaylistItem(
                item_key="T1#2",
                position=1,
                track_key="T1",
                track_id="T1",
                uri="spotify:track:T1",
                name="Song T1",
                artists="Artysta",
                image_url=None,
                duration_ms=1000,
                is_local=False,
                is_duplicate=True,
            ),
            PlaylistItem(
                item_key="T2#1",
                position=2,
                track_key="T2",
                track_id="T2",
                uri="spotify:track:T2",
                name="Song T2",
                artists="Artysta",
                image_url=None,
                duration_ms=1000,
                is_local=False,
                is_duplicate=False,
            ),
        ]
        self.repo.sync_playlist(self.playlist, "Testy", items)
        session = self.make_session()
        self.assertEqual(session.progress.active_count, 2)
        self.assertEqual({session.left.track_key, session.right.track_key}, {"T1", "T2"})
        result = session.record_vote("left")
        self.assertEqual(result.progress.votes, 1)
        self.assertIsNotNone(session.left)


if __name__ == "__main__":
    unittest.main()
