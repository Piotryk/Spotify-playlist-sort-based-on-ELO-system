import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from ui.app import SortApp


class _FakeVar:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class AutoPauseTests(unittest.TestCase):
    def make_app(self, auto_pause_enabled):
        app = object.__new__(SortApp)
        app._publishing = False
        app._playback_active = True
        app._last_vote_ts = 0.0
        app.auto_pause_var = _FakeVar(auto_pause_enabled)
        app._request_pause = Mock()
        app._publish_waiting_for_vote = True
        app.reset_status_var = _FakeVar("")
        app._set_reset_status = Mock()
        app._render_pair = Mock()
        app._render_ranking = Mock()
        app._update_controls = Mock()
        app.last_vote_var = _FakeVar("")

        left = SimpleNamespace(name="Left", track_key="left")
        right = SimpleNamespace(name="Right", track_key="right")
        result = SimpleNamespace(
            is_draw=False,
            winner_key="left",
            loser_key="right",
            winner_name="Left",
            loser_name="Right",
            winner_rating_before=1500.0,
            winner_rating_after=1510.0,
            loser_rating_before=1500.0,
            loser_rating_after=1490.0,
            left=right,
            right=left,
        )
        app.session = SimpleNamespace(
            left=left,
            right=right,
            record_vote=Mock(return_value=result),
        )
        return app

    def test_unchecked_auto_pause_keeps_playback_running_after_vote(self):
        app = self.make_app(auto_pause_enabled=False)

        SortApp._vote(app, "left")

        app._request_pause.assert_not_called()

    def test_checked_auto_pause_pauses_after_vote(self):
        app = self.make_app(auto_pause_enabled=True)

        SortApp._vote(app, "left")

        app._request_pause.assert_called_once_with(silent=True)

    def test_checked_auto_pause_pauses_after_draw(self):
        app = self.make_app(auto_pause_enabled=True)
        app.session.record_vote.return_value.is_draw = True

        SortApp._vote(app, "draw")

        app._request_pause.assert_called_once_with(silent=True)

    def test_auto_pause_preference_defaults_on_and_persists_changes(self):
        settings = {}
        repo = SimpleNamespace(
            get_setting=lambda key, default=None: settings.get(key, default),
            set_setting=lambda key, value: settings.__setitem__(key, value),
        )
        app = object.__new__(SortApp)
        app.session = SimpleNamespace(repo=repo)

        self.assertTrue(SortApp._load_auto_pause_preference(app))
        settings["auto_pause_after_vote"] = "0"
        self.assertFalse(SortApp._load_auto_pause_preference(app))

        app.auto_pause_var = _FakeVar(True)
        SortApp._save_auto_pause_preference(app)
        self.assertEqual(settings["auto_pause_after_vote"], "1")
        app.auto_pause_var.set(False)
        SortApp._save_auto_pause_preference(app)
        self.assertEqual(settings["auto_pause_after_vote"], "0")


if __name__ == "__main__":
    unittest.main()