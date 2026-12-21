import unittest

from models import PlaylistSummary
from ui.chooser import format_playlist_meta, format_track_count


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


if __name__ == "__main__":
    unittest.main()
