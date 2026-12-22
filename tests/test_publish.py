import random
import unittest
from dataclasses import replace

from models import PlaylistData, PlaylistItem, Rating
from publisher import (
    Publisher,
    PublishError,
    build_target_order,
    describe_sync_changes,
    plan_reorders,
    simulate_reorder,
)
from repository import Repository
from spotify_service import SpotifyService, translate_publish_error
from spotipy.exceptions import SpotifyException


def make_item(
    position,
    track_key,
    occurrence=1,
    *,
    name=None,
    uri=None,
    is_local=False,
    is_duplicate=False,
    duration_ms=200000,
):
    if uri is None:
        uri = f"spotify:track:{track_key}"
    return PlaylistItem(
        item_key=f"{track_key}#{occurrence}",
        position=position,
        track_key=track_key,
        track_id=None if is_local else track_key,
        uri=uri,
        name=name or f"Utwór {track_key}",
        artists="Artysta",
        image_url=None,
        duration_ms=duration_ms,
        is_local=is_local,
        is_duplicate=is_duplicate,
    )


def make_rating(track_key, rating=1500.0, wins=0, games=0):
    return Rating(
        track_key=track_key,
        track_id=track_key,
        uri=f"spotify:track:{track_key}",
        name=f"Utwór {track_key}",
        artists="Artysta",
        image_url=None,
        duration_ms=200000,
        is_local=False,
        rating=rating,
        games=games,
        wins=wins,
        losses=max(0, games - wins),
    )


class BuildTargetOrderTest(unittest.TestCase):
    def test_orders_primaries_by_rating_wins_position_and_duplicates_last(self):
        items = [
            make_item(0, "A"),
            make_item(1, "B"),
            make_item(2, "C"),
            make_item(3, "D"),
            make_item(4, "A", occurrence=2, is_duplicate=True),
            make_item(5, "E"),
        ]
        ratings = {
            "A": make_rating("A", 1600.0, wins=2),
            "B": make_rating("B", 1500.0, wins=3),
            "C": make_rating("C", 1500.0, wins=3),
            "D": make_rating("D", 1700.0, wins=1),
            "E": make_rating("E", 1400.0, wins=9),
        }
        target = build_target_order(items, ratings)
        self.assertEqual(
            [item.item_key for item in target],
            ["D#1", "A#1", "B#1", "C#1", "E#1", "A#2"],
        )

    def test_missing_rating_defaults_to_initial(self):
        items = [make_item(0, "A"), make_item(1, "B")]
        ratings = {"A": make_rating("A", 1400.0, wins=0)}
        target = build_target_order(items, ratings)
        self.assertEqual([item.track_key for item in target], ["B", "A"])

    def test_empty_playlist(self):
        self.assertEqual(build_target_order([], {}), [])


class SimulateAndPlanTest(unittest.TestCase):
    def test_simulate_move_forward(self):
        self.assertEqual(
            simulate_reorder(["A", "B", "C", "D"], 0, 3, 1),
            ["B", "C", "A", "D"],
        )

    def test_simulate_move_backward(self):
        self.assertEqual(
            simulate_reorder(["A", "B", "C", "D"], 2, 0, 1),
            ["C", "A", "B", "D"],
        )

    def test_simulate_move_to_end(self):
        self.assertEqual(
            simulate_reorder(["A", "B", "C"], 1, 3, 1),
            ["A", "C", "B"],
        )

    def test_simulate_validation(self):
        with self.assertRaises(ValueError):
            simulate_reorder(["A", "B"], 2, 0)
        with self.assertRaises(ValueError):
            simulate_reorder(["A", "B"], 0, 3)
        with self.assertRaises(ValueError):
            simulate_reorder(["A", "B"], 1, 0, range_length=2)

    def test_plan_identity_is_empty(self):
        self.assertEqual(plan_reorders(["A", "B", "C"], ["A", "B", "C"]), [])

    def test_plan_simple_permutation(self):
        current = ["C", "A", "B", "D"]
        target = ["A", "B", "C", "D"]
        ops = plan_reorders(current, target)
        self.assertEqual(ops, [(1, 0), (2, 1)])
        state = list(current)
        for start, insert_before in ops:
            state = simulate_reorder(state, start, insert_before, 1)
        self.assertEqual(state, target)

    def test_plan_reconstructs_random_permutations(self):
        rng = random.Random(1234)
        for n in (1, 2, 3, 5, 12, 40):
            base = [f"K{i}" for i in range(n)]
            for _ in range(5):
                target = list(base)
                rng.shuffle(target)
                ops = plan_reorders(base, target)
                state = list(base)
                for start, insert_before in ops:
                    state = simulate_reorder(state, start, insert_before, 1)
                self.assertEqual(state, target)

    def test_plan_validation(self):
        with self.assertRaises(ValueError):
            plan_reorders(["A", "B"], ["A", "B", "C"])
        with self.assertRaises(ValueError):
            plan_reorders(["A", "A"], ["A", "A"])
        with self.assertRaises(ValueError):
            plan_reorders(["A", "B"], ["A", "C"])


class FakePublishService:
    def __init__(self, items, snapshot="s0", apply=True):
        self.items = list(items)
        self.snapshot = snapshot
        self.apply = apply
        self.fetch_calls = []
        self.reorder_calls = []
        self.remove_calls = []
        self.fail_at_call = None

    def fetch_playlist(self, playlist_id):
        self.fetch_calls.append(playlist_id)
        return PlaylistData(
            playlist_id=playlist_id,
            name="Testy",
            snapshot_id=self.snapshot,
            items=tuple(self.items),
        )

    def reorder_playlist_items(
        self, playlist_id, range_start, insert_before, range_length=1, snapshot_id=None
    ):
        call_index = len(self.reorder_calls) + 1
        self.reorder_calls.append(
            {
                "playlist_id": playlist_id,
                "range_start": range_start,
                "insert_before": insert_before,
                "range_length": range_length,
                "snapshot_id": snapshot_id,
            }
        )
        if self.fail_at_call == call_index:
            raise PublishError("Spotify odrzuciło zmianę kolejności.", "forbidden")
        if self.snapshot is not None and snapshot_id != self.snapshot:
            raise PublishError("Nieaktualny snapshot.", "snapshot")
        if self.apply:
            keys = [item.item_key for item in self.items]
            new_keys = simulate_reorder(keys, range_start, insert_before, range_length)
            by_key = {item.item_key: item for item in self.items}
            self.items = [
                replace(by_key[key], position=index)
                for index, key in enumerate(new_keys)
            ]
        if self.snapshot is not None:
            self.snapshot = f"s{call_index}"
        return self.snapshot

    def remove_playlist_items(self, playlist_id, items, snapshot_id=None):
        self.remove_calls.append(
            {
                "playlist_id": playlist_id,
                "items": items,
                "snapshot_id": snapshot_id,
            }
        )
        positions = {
            position
            for item in items
            for position in item.get("positions", [])
        }
        self.items = [
            replace(item, position=index)
            for index, item in enumerate(self.items)
            if item.position not in positions
        ]
        self.snapshot = f"remove{len(self.remove_calls)}"
        return self.snapshot


class PublisherTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repository(":memory:")
        self.addCleanup(self.repo.close)
        self.playlist_id = "PL_PUB"

    def set_rating(self, track_key, rating, wins=0, games=0):
        with self.repo.conn:
            self.repo.conn.execute(
                "UPDATE ratings SET rating = ?, wins = ?, games = ?, losses = ? "
                "WHERE playlist_id = ? AND track_key = ?",
                (float(rating), int(wins), int(games), int(games) - int(wins),
                 self.playlist_id, track_key),
            )

    def test_publish_reorders_to_rating_order_and_verifies(self):
        items = [
            make_item(0, "C"),
            make_item(1, "A"),
            make_item(2, "B"),
            make_item(3, "D"),
        ]
        service = FakePublishService(items)
        publisher = Publisher(service, self.repo, self.playlist_id)
        self.repo.sync_playlist(
            self.playlist_id, "Testy", items, snapshot_id="s0", initial_rating=1500.0
        )
        self.set_rating("A", 1700.0, wins=3, games=3)
        self.set_rating("B", 1600.0, wins=1, games=2)
        self.set_rating("C", 1500.0, wins=0, games=2)
        self.set_rating("D", 1400.0, wins=0, games=2)

        progress = []
        result = publisher.publish(
            progress_callback=lambda done, total: progress.append((done, total))
        )

        self.assertTrue(result.verified)
        self.assertEqual(result.operations, 2)
        self.assertEqual(result.total_items, 4)
        self.assertIsNone(result.first_mismatch_index)
        self.assertIsNone(result.expected_title)
        self.assertIsNone(result.actual_title)
        self.assertEqual([item.track_key for item in service.items], ["A", "B", "C", "D"])
        self.assertEqual(progress, [(0, 2), (1, 2), (2, 2)])
        self.assertEqual(len(service.fetch_calls), 2)
        self.assertEqual(
            [call["snapshot_id"] for call in service.reorder_calls], ["s0", "s1"]
        )
        self.assertEqual(
            [(call["range_start"], call["insert_before"]) for call in service.reorder_calls],
            [(1, 0), (2, 1)],
        )
        self.assertTrue(all(call["range_length"] == 1 for call in service.reorder_calls))

        ratings = {
            track.track_key: track
            for track in self.repo.get_active_tracks(self.playlist_id)
        }
        self.assertEqual(ratings["A"].rating, 1700.0)
        self.assertEqual(ratings["A"].games, 3)
        self.assertEqual(ratings["D"].rating, 1400.0)

    def test_publish_uses_elo_wins_and_puts_duplicates_at_end(self):
        items = [
            make_item(0, "A"),
            make_item(1, "B"),
            make_item(2, "A", occurrence=2, is_duplicate=True),
            make_item(3, "C"),
            make_item(4, "L", uri="spotify:local:X:Y:Z:10", is_local=True),
        ]
        service = FakePublishService(items)
        publisher = Publisher(service, self.repo, self.playlist_id)

        # Najpierw sync, zeby utworzyc ratingi, potem ustawiamy wyniki.
        self.repo.sync_playlist(
            self.playlist_id, "Testy", items, snapshot_id="s0", initial_rating=1500.0
        )
        self.set_rating("C", 1800.0, wins=5, games=5)
        self.set_rating("B", 1550.0, wins=3, games=5)
        self.set_rating("A", 1200.0, wins=0, games=5)
        self.set_rating("L", 1600.0, wins=2, games=3)

        result = publisher.publish()

        self.assertTrue(result.verified)
        self.assertEqual(
            [item.item_key for item in service.items],
            ["C#1", "L#1", "B#1", "A#1", "A#2"],
        )
        self.assertEqual(result.operations, len(service.reorder_calls))
        active = self.repo.get_active_tracks(self.playlist_id)
        self.assertEqual(len(active), 4)

    def test_publish_removes_all_marked_track_occurrences_and_keeps_marked_local(self):
        local = make_item(
            3,
            "L",
            uri="spotify:local:Artist:Album:Title:180",
            is_local=True,
        )
        items = [
            make_item(0, "A", occurrence=1),
            make_item(1, "B"),
            make_item(2, "A", occurrence=2, is_duplicate=True),
            local,
        ]
        service = FakePublishService(items)
        publisher = Publisher(service, self.repo, self.playlist_id)
        self.repo.sync_playlist(self.playlist_id, "Testy", items, snapshot_id="s0")
        with self.repo.conn:
            self.repo.conn.execute(
                "UPDATE ratings SET marked_for_removal = 1 "
                "WHERE playlist_id = ? AND track_key IN ('A', 'L')",
                (self.playlist_id,),
            )

        result = publisher.publish()

        self.assertTrue(result.verified)
        self.assertEqual(result.removed_count, 2)
        self.assertEqual(result.unremovable_count, 1)
        self.assertEqual([item.item_key for item in service.items], ["B#1", "L#1"])
        self.assertEqual(len(service.remove_calls), 1)
        self.assertEqual(
            service.remove_calls[0]["items"],
            [{"uri": "spotify:track:A", "positions": [0, 2]}],
        )
        self.assertFalse(self.repo.get_track_rating(self.playlist_id, "A").active)
        local_rating = self.repo.get_track_rating(self.playlist_id, "L")
        self.assertTrue(local_rating.active)
        self.assertTrue(local_rating.marked_for_removal)

    def test_publish_identity_order_makes_no_calls(self):
        items = [make_item(0, "A"), make_item(1, "B")]
        service = FakePublishService(items)
        publisher = Publisher(service, self.repo, self.playlist_id)

        result = publisher.publish()

        self.assertTrue(result.verified)
        self.assertEqual(result.operations, 0)
        self.assertEqual(service.reorder_calls, [])
        self.assertEqual(len(service.fetch_calls), 2)

    def test_publish_detects_unverified_order_after_readback(self):
        items = [make_item(0, "C"), make_item(1, "A"), make_item(2, "B")]
        service = FakePublishService(items, apply=False)
        publisher = Publisher(service, self.repo, self.playlist_id)
        self.repo.sync_playlist(self.playlist_id, "Testy", items, snapshot_id="s0")
        self.set_rating("A", 1700.0, wins=2, games=2)
        self.set_rating("B", 1500.0, wins=0, games=1)
        self.set_rating("C", 1300.0, wins=0, games=1)

        result = publisher.publish()

        self.assertFalse(result.verified)
        self.assertEqual(result.first_mismatch_index, 0)
        self.assertEqual(result.expected_title, "Utwór A")
        self.assertEqual(result.actual_title, "Utwór C")
        self.assertEqual(result.operations, 2)
        self.assertEqual(len(service.fetch_calls), 2)

    def test_publish_detects_removed_item_during_readback(self):
        items = [make_item(0, "C"), make_item(1, "A"), make_item(2, "B")]

        class ShrinkingReadbackService(FakePublishService):
            def fetch_playlist(self, playlist_id):
                data = super().fetch_playlist(playlist_id)
                if len(self.fetch_calls) >= 2:
                    return PlaylistData(
                        data.playlist_id,
                        data.name,
                        data.snapshot_id,
                        data.items[:-1],
                    )
                return data

        service = ShrinkingReadbackService(items)
        publisher = Publisher(service, self.repo, self.playlist_id)
        self.repo.sync_playlist(self.playlist_id, "Testy", items, snapshot_id="s0")
        self.set_rating("A", 1700.0, wins=2, games=2)
        self.set_rating("B", 1500.0, wins=0, games=1)
        self.set_rating("C", 1300.0, wins=0, games=1)

        result = publisher.publish()

        self.assertFalse(result.verified)
        self.assertEqual(result.total_items, 2)
        self.assertEqual(result.first_mismatch_index, 2)
        self.assertEqual(result.expected_title, "Utwór C")
        self.assertIsNone(result.actual_title)

    def test_publish_empty_playlist_raises_empty_error(self):
        service = FakePublishService([])
        publisher = Publisher(service, self.repo, self.playlist_id)
        with self.assertRaises(PublishError) as ctx:
            publisher.publish()
        self.assertEqual(ctx.exception.code, "empty")
        self.assertEqual(service.reorder_calls, [])
        self.assertEqual(len(service.fetch_calls), 1)

    def test_publish_propagates_service_error_midway(self):
        items = [make_item(0, "C"), make_item(1, "A"), make_item(2, "B")]
        service = FakePublishService(items)
        service.fail_at_call = 2
        publisher = Publisher(service, self.repo, self.playlist_id)
        self.repo.sync_playlist(self.playlist_id, "Testy", items, snapshot_id="s0")
        self.set_rating("A", 1700.0, wins=2, games=2)
        self.set_rating("B", 1500.0, wins=0, games=1)
        self.set_rating("C", 1300.0, wins=0, games=1)

        with self.assertRaises(PublishError) as ctx:
            publisher.publish()
        self.assertEqual(ctx.exception.code, "forbidden")
        self.assertEqual(len(service.reorder_calls), 2)
        self.assertEqual(len(service.fetch_calls), 1)

    def test_publish_new_track_gets_initial_rating_and_is_verified(self):
        items = [make_item(0, "NEW"), make_item(1, "OLD")]
        service = FakePublishService(items)
        publisher = Publisher(service, self.repo, self.playlist_id)
        # OLD znany z wyzszym ratingiem, NEW jest nowy -> 1500.
        seed = [make_item(0, "OLD")]
        self.repo.sync_playlist(self.playlist_id, "Testy", seed, snapshot_id="s0")
        self.set_rating("OLD", 1700.0, wins=4, games=4)

        result = publisher.publish()

        self.assertTrue(result.verified)
        self.assertEqual([item.track_key for item in service.items], ["OLD", "NEW"])
        self.assertIn("NEW", result.sync.new_keys)
        rating = self.repo.get_track_rating(self.playlist_id, "NEW")
        self.assertEqual(rating.rating, 1500.0)
        self.assertEqual(rating.games, 0)


class TranslatePublishErrorTest(unittest.TestCase):
    def error(self, status, message, reason=None):
        return SpotifyException(
            status, -1, f"https://api.spotify.com/v1/playlists/PL/items:\n {message}",
            reason=reason,
        )

    def test_status_mapping(self):
        self.assertEqual(
            translate_publish_error(self.error(401, "Invalid access token")).code,
            "auth",
        )
        self.assertEqual(
            translate_publish_error(self.error(404, "Not found")).code,
            "not_found",
        )
        self.assertEqual(
            translate_publish_error(self.error(429, "Too many requests")).code,
            "rate_limit",
        )
        self.assertEqual(
            translate_publish_error(self.error(400, "Invalid playlist snapshot")).code,
            "snapshot",
        )
        self.assertEqual(
            translate_publish_error(self.error(500, "Something broke")).code,
            "unknown",
        )

    def test_forbidden_scope_vs_other(self):
        scope = translate_publish_error(
            self.error(403, "The user does not have the required scope")
        )
        self.assertEqual(scope.code, "scope")
        self.assertIn("SCOPE_MASTER", scope.message)
        other = translate_publish_error(self.error(403, "Forbidden"))
        self.assertEqual(other.code, "forbidden")
        self.assertIn("Spotify", other.message)

    def test_unknown_contains_message(self):
        error = translate_publish_error(self.error(500, "Something broke"))
        self.assertIn("Something broke", error.message)


class FakeReorderClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []
        self.remove_calls = []

    def playlist_remove_specific_occurrences_of_items(
        self, playlist_id, items, snapshot_id=None
    ):
        self.remove_calls.append(
            {
                "playlist_id": playlist_id,
                "items": items,
                "snapshot_id": snapshot_id,
            }
        )
        if self.error is not None:
            raise self.error
        return self.response

    def playlist_reorder_items(
        self, playlist_id, range_start=None, insert_before=None,
        range_length=1, snapshot_id=None
    ):
        self.calls.append(
            {
                "playlist_id": playlist_id,
                "range_start": range_start,
                "insert_before": insert_before,
                "range_length": range_length,
                "snapshot_id": snapshot_id,
            }
        )
        if self.error is not None:
            raise self.error
        return self.response


class SpotifyServicePublishTest(unittest.TestCase):
    def service(self, client):
        service = object.__new__(SpotifyService)
        service._client = client
        return service

    def test_reorder_passes_arguments_and_returns_new_snapshot(self):
        client = FakeReorderClient(response={"snapshot_id": "NEW_SNAP"})
        result = self.service(client).reorder_playlist_items(
            "PL1", 2, 0, range_length=1, snapshot_id="OLD_SNAP"
        )
        self.assertEqual(result, "NEW_SNAP")
        self.assertEqual(
            client.calls,
            [
                {
                    "playlist_id": "PL1",
                    "range_start": 2,
                    "insert_before": 0,
                    "range_length": 1,
                    "snapshot_id": "OLD_SNAP",
                }
            ],
        )

    def test_remove_passes_positions_and_returns_new_snapshot(self):
        client = FakeReorderClient(response={"snapshot_id": "REMOVED"})
        items = [{"uri": "spotify:track:A", "positions": [0, 3]}]

        result = self.service(client).remove_playlist_items(
            "PL1", items, snapshot_id="OLD_SNAP"
        )

        self.assertEqual(result, "REMOVED")
        self.assertEqual(
            client.remove_calls,
            [
                {
                    "playlist_id": "PL1",
                    "items": items,
                    "snapshot_id": "OLD_SNAP",
                }
            ],
        )

    def test_remove_translates_spotify_error(self):
        error = SpotifyException(
            403, -1, "https://api.spotify.com/v1/playlists/PL1/items:\n Forbidden"
        )
        with self.assertRaises(PublishError) as ctx:
            self.service(FakeReorderClient(error=error)).remove_playlist_items(
                "PL1", [{"uri": "spotify:track:A", "positions": [0]}]
            )
        self.assertEqual(ctx.exception.code, "forbidden")

    def test_reorder_handles_missing_response_or_snapshot(self):
        self.assertIsNone(self.service(FakeReorderClient(response=None)).reorder_playlist_items("PL1", 0, 1))
        self.assertIsNone(self.service(FakeReorderClient(response={})).reorder_playlist_items("PL1", 0, 1))

    def test_reorder_translates_spotify_error(self):
        error = SpotifyException(
            403, -1, "https://api.spotify.com/v1/playlists/PL1/items:\n Forbidden"
        )
        with self.assertRaises(PublishError) as ctx:
            self.service(FakeReorderClient(error=error)).reorder_playlist_items("PL1", 0, 1)
        self.assertEqual(ctx.exception.code, "forbidden")


class DescribeSyncChangesTest(unittest.TestCase):
    def test_empty_changes(self):
        from models import SyncResult

        sync = SyncResult((), (), (), 2, 0, 2)
        self.assertEqual(describe_sync_changes(sync), "")

    def test_lists_changes(self):
        from models import SyncResult

        sync = SyncResult(("A",), ("B",), ("C", "D"), 2, 1, 5)
        description = describe_sync_changes(sync)
        self.assertIn("nowe utwory: 1", description)
        self.assertIn("usunięte: 2", description)
        self.assertIn("przywrócone: 1", description)


if __name__ == "__main__":
    unittest.main()
