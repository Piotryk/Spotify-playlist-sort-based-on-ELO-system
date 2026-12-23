import unittest

from models import PlaylistSummary
from ui.playlist_chooser import (
    format_playlist_items_progress,
    format_playlist_list_progress,
    format_playlist_loading_title,
    format_playlist_meta,
    format_track_count,
)


class ChooserFormatTest(unittest.TestCase):
    def test_polish_track_count_forms(self):
        cases = {
            0: "0 utworów",
            1: "1 utwór",
            2: "2 utwory",
            4: "4 utwory",
            5: "5 utworów",
            12: "12 utworów",
            13: "13 utworów",
            14: "14 utworów",
            22: "22 utwory",
            112: "112 utworów",
            None: "? utworów",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(format_track_count(value), expected)

    def test_playlist_meta_includes_owner_when_present(self):
        with_owner = PlaylistSummary("PL", "Nazwa", 3, "Ala", None)
        without_owner = PlaylistSummary("PL", "Nazwa", 3, "", None)
        self.assertEqual(format_playlist_meta(with_owner), "3 utwory • Ala")
        self.assertEqual(format_playlist_meta(without_owner), "3 utwory")

    def test_loading_progress_texts(self):
        self.assertEqual(
            format_playlist_list_progress(50, 150),
            "Załadowano 50 z 150 playlist",
        )
        self.assertEqual(
            format_playlist_list_progress(50, None), "Pobrano playlist: 50"
        )
        self.assertEqual(
            format_playlist_items_progress(37, 120),
            "Załadowano 37 z 120 utworów",
        )
        self.assertEqual(
            format_playlist_items_progress(37, None),
            "Załadowano 37 utworów",
        )
        self.assertEqual(
            format_playlist_loading_title("Moja lista"),
            "Ładowanie playlisty Moja lista",
        )
        title = format_playlist_loading_title(
            "Bardzo długa nazwa playlisty która się nie zmieści",
            measure=lambda s: len(s) * 10,
            max_width=200,
        )
        self.assertTrue(title.startswith("Ładowanie"))
        self.assertTrue(title.endswith("…"))
        self.assertNotIn("\n", title)

    def test_english_track_counts_and_loading_progress(self):
        self.assertEqual(format_track_count(1, "en"), "1 track")
        self.assertEqual(format_track_count(2, "en"), "2 tracks")
        self.assertEqual(format_playlist_meta(PlaylistSummary("PL", "Name", 3, "Owner", None), "en"), "3 tracks • Owner")
        self.assertEqual(
            format_playlist_list_progress(2, 5, "en"), "Loaded 2 of 5 playlists"
        )
        self.assertEqual(
            format_playlist_items_progress(3, None, "en"), "Tracks loaded: 3"
        )
        self.assertEqual(
            format_playlist_loading_title("My playlist", language="en"),
            "Loading playlist My playlist",
        )


if __name__ == "__main__":
    unittest.main()
