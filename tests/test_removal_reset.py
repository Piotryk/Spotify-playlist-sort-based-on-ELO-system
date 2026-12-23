import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from models import Rating
from ui.sort_view import ACCENT, SortView


class RemovalResetTests(unittest.TestCase):
    def make_app(self):
        app = object.__new__(SortView)
        app.root = object()
        app.language = "pl"
        app._publishing = False
        app._set_reset_status = Mock()
        app._render_pair = Mock()
        app._render_ranking = Mock()
        session = SimpleNamespace(
            playlist_id="PL",
            repo=SimpleNamespace(reset_removal_marks=Mock(return_value=2)),
            left=self.make_track("A"),
            right=self.make_track("B"),
        )
        app.session = session

        def refresh_current_pair():
            session.left = replace(session.left, marked_for_removal=False)
            session.right = replace(session.right, marked_for_removal=False)

        session.refresh_current_pair = Mock(side_effect=refresh_current_pair)
        return app

    @staticmethod
    def make_track(track_key):
        return Rating(
            track_key=track_key,
            track_id=track_key,
            uri=f"spotify:track:{track_key}",
            name=f"Song {track_key}",
            artists="Artist",
            image_url=None,
            duration_ms=180000,
            is_local=False,
            rating=1500.0,
            games=0,
            wins=0,
            losses=0,
            marked_for_removal=True,
        )

    def test_confirmed_reset_clears_marks_and_refreshes_pair_and_ranking(self):
        app = self.make_app()

        with patch("ui.sort_view.ask_ok_cancel", return_value=True):
            SortView._reset_removal_marks(app)

        app.session.repo.reset_removal_marks.assert_called_once_with("PL")
        app.session.refresh_current_pair.assert_called_once_with()
        self.assertFalse(app.session.left.marked_for_removal)
        self.assertFalse(app.session.right.marked_for_removal)
        app._render_pair.assert_called_once_with(app.session.left, app.session.right)
        app._render_ranking.assert_called_once_with()
        app._set_reset_status.assert_called_once_with(
            "Wyczyszczono oznaczenia do usunięcia: 2 utworów.", ACCENT
        )

    def test_cancelled_reset_does_not_change_marks(self):
        app = self.make_app()

        with patch("ui.sort_view.ask_ok_cancel", return_value=False):
            SortView._reset_removal_marks(app)

        app.session.repo.reset_removal_marks.assert_not_called()
        app.session.refresh_current_pair.assert_not_called()
        self.assertTrue(app.session.left.marked_for_removal)
        self.assertTrue(app.session.right.marked_for_removal)
        app._render_pair.assert_not_called()
        app._render_ranking.assert_not_called()

    def test_reset_is_ignored_while_publishing(self):
        app = self.make_app()
        app._publishing = True

        with patch("ui.sort_view.ask_ok_cancel") as askokcancel:
            SortView._reset_removal_marks(app)

        askokcancel.assert_not_called()
        app.session.repo.reset_removal_marks.assert_not_called()


if __name__ == "__main__":
    unittest.main()