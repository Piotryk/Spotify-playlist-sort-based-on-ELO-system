import random
import tempfile
import unittest
from pathlib import Path

from elo import EloConfig
from local_files import is_local_file_track, is_local_files_episode
from models import PlaylistItem
from repository import Repository
from sorter import SortSession
from spotify_service import build_playlist_items


def make_item(
    position,
    track_key,
    *,
    occurrence=1,
    is_duplicate=False,
    track_id=None,
    uri=None,
    name=None,
    artists="Artysta",
    is_local=False,
):
    return PlaylistItem(
        item_key=f"{track_key}#{occurrence}",
        position=position,
        track_key=track_key,
        track_id=track_id if track_id is not None else track_key,
        uri=uri if uri is not None else f"spotify:track:{track_key}",
        name=name if name is not None else f"Tytuł {track_key}",
        artists=artists,
        image_url=None,
        duration_ms=200000,
        is_local=is_local,
        is_duplicate=is_duplicate,
    )


class LocalFilesHelperTest(unittest.TestCase):
    def test_classic_local_is_recognized_by_flag_or_uri(self):
        self.assertTrue(is_local_file_track(True, None, ""))
        self.assertTrue(
            is_local_file_track(
                False, "spotify:local:Artist:Album:Title:180", "Artysta"
            )
        )
        self.assertFalse(
            is_local_file_track(False, "spotify:track:T1", "Artysta")
        )

    def test_local_files_episode_is_recognized_only_by_show_name(self):
        self.assertTrue(
            is_local_file_track(False, "spotify:episode:EP1", "Local Files")
        )
        self.assertTrue(
            is_local_file_track(False, "spotify:episode:EP1", "  local files ")
        )
        self.assertTrue(
            is_local_files_episode("spotify:episode:EP1", "LOCAL FILES")
        )
        self.assertFalse(
            is_local_file_track(False, "spotify:episode:EP2", "Zwykły Podcast")
        )
        self.assertFalse(
            is_local_file_track(False, "spotify:episode:EP3", "Piotryk")
        )
        self.assertFalse(
            is_local_file_track(False, "spotify:episode:EP4", "")
        )
        # Zwykły utwór z wykonawcą o podobnej nazwie to nie plik lokalny.
        self.assertFalse(
            is_local_file_track(False, "spotify:track:T1", "Local Files")
        )
        # Samo `is_local=False` bez URI episode nie wystarcza dla Local Files.
        self.assertFalse(is_local_files_episode(None, "Local Files"))


class LocalFilesCounterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.db"
        self.repo = Repository(self.db_path)
        self.addCleanup(self._close_repo)
        self.playlist = "PL_LOCAL"

    def _close_repo(self):
        try:
            self.repo.close()
        except Exception:
            pass

    def make_session(self):
        return SortSession(
            self.repo,
            self.playlist,
            elo_config=EloConfig(min_games=5),
            rng=random.Random(1),
        )

    def _mixed_items(self):
        local_uri = "spotify:local:Gospel::Psychowizja:210"
        classic_key = "local:" + local_uri
        return [
            make_item(
                0,
                classic_key,
                track_id=None,
                uri=local_uri,
                artists="Gospel",
                is_local=True,
            ),
            make_item(
                1,
                classic_key,
                occurrence=2,
                is_duplicate=True,
                track_id=None,
                uri=local_uri,
                artists="Gospel",
                is_local=True,
            ),
            make_item(
                2,
                "EP1",
                uri="spotify:episode:EP1",
                artists="Local Files",
            ),
            make_item(
                3,
                "EP1",
                occurrence=2,
                is_duplicate=True,
                uri="spotify:episode:EP1",
                artists="Local Files",
            ),
            make_item(
                4,
                "EP2",
                uri="spotify:episode:EP2",
                artists="Zwykły Podcast",
            ),
            make_item(5, "T1"),
            make_item(
                6,
                "EP3",
                uri="spotify:episode:EP3",
                artists="Local Files",
            ),
        ]

    def test_progress_counts_both_local_formats_and_collapses_duplicates(self):
        self.repo.sync_playlist(self.playlist, "Gospel", self._mixed_items())
        session = self.make_session()
        # Aktywne primary: klasyczny local, EP1, EP2, T1, EP3.
        self.assertEqual(session.progress.active_count, 5)
        self.assertEqual(session.progress.local_count, 3)

    def test_progress_updates_after_sync_and_reopen(self):
        self.repo.sync_playlist(self.playlist, "Gospel", self._mixed_items())
        self.assertEqual(self.make_session().progress.local_count, 3)

        # Po usunieciu klasycznego lokalnego i EP1 zostaje tylko EP3.
        remaining = [
            item
            for item in self._mixed_items()
            if item.track_key not in {"local:spotify:local:Gospel::Psychowizja:210", "EP1"}
        ]
        for position, item in enumerate(remaining):
            remaining[position] = make_item(
                position,
                item.track_key,
                track_id=item.track_id,
                uri=item.uri,
                name=item.name,
                artists=item.artists,
                is_local=item.is_local,
            )
        self.repo.sync_playlist(self.playlist, "Gospel", remaining)

        self.repo.close()
        self.repo = Repository(self.db_path)
        session = self.make_session()
        self.assertEqual(session.progress.active_count, 3)
        self.assertEqual(session.progress.local_count, 1)

    def test_parsed_local_files_episode_counts_after_parsing(self):
        raw = [
            {
                "track": {
                    "id": "EP1",
                    "uri": "spotify:episode:EP1",
                    "name": "Lokalny",
                    "type": "episode",
                    "duration_ms": 1000,
                    "show": {"name": "Local Files", "publisher": "Piotryk"},
                }
            },
            {
                "track": {
                    "id": "EP2",
                    "uri": "spotify:episode:EP2",
                    "name": "Podcast",
                    "type": "episode",
                    "duration_ms": 1000,
                    "show": {"name": "Inny Show", "publisher": "Wydawca"},
                }
            },
        ]
        items = build_playlist_items(raw)
        self.assertFalse(items[0].is_local)
        self.assertEqual(items[0].artists, "Local Files")
        self.repo.sync_playlist(self.playlist, "Mieszana", items)
        session = self.make_session()
        self.assertEqual(session.progress.active_count, 2)
        self.assertEqual(session.progress.local_count, 1)


if __name__ == "__main__":
    unittest.main()
