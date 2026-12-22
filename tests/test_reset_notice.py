import re
import unittest
from pathlib import Path

from ui.sort_view import format_reset_success


class FormatResetSuccessTest(unittest.TestCase):
    def test_explicit_timestamp_and_backup_path(self):
        text = format_reset_success(
            7, 1500.0, Path(r"C:\data\backups\spotify_sort_elo-20261220-124000.db"), "12:40"
        )
        self.assertEqual(
            text,
            "[12:40] Zresetowano ratingi: 7 utworów po 1500 ELO. "
            r"Kopia bazy: C:\data\backups\spotify_sort_elo-20261220-124000.db",
        )
        self.assertTrue(text.startswith("[12:40] Zresetowano ratingi:"))

    def test_default_timestamp_is_current_hh_mm_at_start(self):
        text = format_reset_success(3, 1600.0, "backup.db")
        self.assertRegex(text, r"^\[\d{2}:\d{2}\] Zresetowano ratingi: 3 utworów po 1600 ELO\. Kopia bazy: backup\.db$")
        self.assertRegex(text.split("]")[0], r"^\[\d{2}:\d{2}$")

    def test_missing_backup_path_uses_dash(self):
        text = format_reset_success(1, 1500.0, None, "09:05")
        self.assertEqual(
            text,
            "[09:05] Zresetowano ratingi: 1 utworów po 1500 ELO. Kopia bazy: —",
        )
        self.assertTrue(re.match(r"^\[\d{2}:\d{2}\]", text))

    def test_presorted_mode_reports_positional_range(self):
        text = format_reset_success(
            4, 1500.0, "backup.db", "12:40", rating_mode="presorted"
        )
        self.assertEqual(
            text,
            "[12:40] Zresetowano ratingi: 4 utworów wg kolejności startowej "
            "(1502–1499 ELO). Kopia bazy: backup.db",
        )

    def test_presorted_mode_odd_count_and_empty(self):
        odd = format_reset_success(5, 1500.0, None, "08:00", rating_mode="presorted")
        self.assertEqual(
            odd,
            "[08:00] Zresetowano ratingi: 5 utworów wg kolejności startowej "
            "(1502–1498 ELO). Kopia bazy: —",
        )
        empty = format_reset_success(0, 1500.0, "b.db", "08:00", rating_mode="presorted")
        self.assertEqual(
            empty,
            "[08:00] Zresetowano ratingi: 0 utworów wg kolejności startowej. Kopia bazy: b.db",
        )

    def test_default_mode_keeps_flat_message(self):
        text = format_reset_success(3, 1500.0, "b.db", "08:00", rating_mode="default")
        self.assertEqual(
            text,
            "[08:00] Zresetowano ratingi: 3 utworów po 1500 ELO. Kopia bazy: b.db",
        )


if __name__ == "__main__":
    unittest.main()
