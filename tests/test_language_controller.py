import unittest
from unittest.mock import Mock

from ui.app_controller import AppController


class AppLanguageControllerTests(unittest.TestCase):
    def make_controller(self, chooser=None, sorter=None, language="en"):
        controller = object.__new__(AppController)
        controller.language = language
        controller.repo = Mock()
        controller.root = Mock()
        controller._chooser = chooser
        controller._sort_app = sorter
        return controller

    def test_language_change_persists_and_refreshes_playlist_chooser(self):
        chooser = Mock()
        controller = self.make_controller(chooser=chooser)

        AppController._set_language(controller, "pl")

        self.assertEqual(controller.language, "pl")
        controller.repo.set_setting.assert_called_once_with("ui_language", "pl")
        chooser.set_language.assert_called_once_with("pl")
        controller.root.title.assert_called_once()

    def test_language_change_refreshes_sorter(self):
        sorter = Mock()
        controller = self.make_controller(sorter=sorter)

        AppController._set_language(controller, "pl")

        controller.repo.set_setting.assert_called_once_with("ui_language", "pl")
        sorter.set_language.assert_called_once_with("pl")

    def test_selecting_current_language_does_not_write_setting(self):
        chooser = Mock()
        controller = self.make_controller(chooser=chooser, language="pl")

        AppController._set_language(controller, "pl")

        controller.repo.set_setting.assert_not_called()
        chooser.set_language.assert_not_called()


if __name__ == "__main__":
    unittest.main()