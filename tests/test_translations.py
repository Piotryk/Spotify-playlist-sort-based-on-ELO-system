import unittest

from repository import Repository
from ui.translations import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    fetch_error_text,
    get_saved_language,
    matchmaking_label,
    normalize_language,
    playback_error_text,
    translation_keys,
    tr,
    validate_catalogs,
)


class TranslationCatalogTests(unittest.TestCase):
    def test_catalog_has_both_languages_for_every_entry(self):
        validate_catalogs()
        self.assertIn("en", SUPPORTED_LANGUAGES)
        self.assertIn("pl", SUPPORTED_LANGUAGES)
        self.assertGreater(len(translation_keys()), 100)

    def test_english_is_default_and_unknown_language_falls_back_to_english(self):
        self.assertEqual(DEFAULT_LANGUAGE, "en")
        self.assertEqual(normalize_language("fr"), "en")
        self.assertEqual(tr("chooser.heading", "fr"), "Your playlists")

    def test_templates_keep_dynamic_values(self):
        self.assertEqual(
            tr("loading.track_progress", "en", loaded=3, total=9),
            "Loaded 3 of 9 tracks",
        )
        self.assertIn("3 z 9", tr("loading.track_progress", "pl", loaded=3, total=9))
        self.assertIn(
            "Shift+←", tr("sort.play_start", "en", shortcut="Shift+←")
        )
        self.assertIn(
            "Ctrl+→", tr("sort.play_minute", "pl", shortcut="Ctrl+→")
        )

    def test_language_setting_defaults_validates_and_persists(self):
        repo = Repository(":memory:")
        self.addCleanup(repo.close)

        self.assertEqual(get_saved_language(repo), "en")
        repo.set_setting("ui_language", "pl")
        self.assertEqual(get_saved_language(repo), "pl")
        repo.set_setting("ui_language", "unsupported")
        self.assertEqual(get_saved_language(repo), "en")

    def test_matchmaking_labels_follow_selected_language(self):
        self.assertEqual(matchmaking_label("mini_tournament", "en"), "Mini-tournament (default)")
        self.assertEqual(matchmaking_label("mini_tournament", "pl"), "Mini-turniej (domyślny)")

    def test_api_errors_are_localized_and_retain_diagnostic_details(self):
        self.assertIn("HTTP 503", fetch_error_text(503, "", "en"))
        self.assertIn("HTTP 503", fetch_error_text(503, "", "pl"))
        self.assertIn("PL", playback_error_text("unavailable", "kraj: PL", "en"))
        self.assertIn("Szczegóły techniczne", playback_error_text("unknown", "API detail", "pl"))


if __name__ == "__main__":
    unittest.main()