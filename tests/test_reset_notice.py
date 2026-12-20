import re
import unittest
from pathlib import Path

from ui.app import format_reset_success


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


if __name__ == "__main__":
    unittest.main()
