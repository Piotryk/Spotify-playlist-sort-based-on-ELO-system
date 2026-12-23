import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ui.sort_view import SortView, WARN


class _FakeVar:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class AutoPauseTests(unittest.TestCase):
    def make_app(self, auto_pause_enabled):
        app = object.__new__(SortView)
        app.language = "pl"
        app._publishing = False
        app._playback_active = True
        app._last_vote_ts = 0.0
        app.auto_pause_var = _FakeVar(auto_pause_enabled)
        app._request_pause = Mock()
        app._publish_waiting_for_vote = True
        app._ranking_highlights = {}
        app.reset_status_var = _FakeVar("")
        app._set_reset_status = Mock()
        app._render_pair = Mock()
        app._render_ranking = Mock()
        app._update_controls = Mock()
        app.last_vote_var = _FakeVar("")
        app.cards = {
            "left": {"remove_var": _FakeVar(True)},
            "right": {"remove_var": _FakeVar(False)},
        }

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

        SortView._vote(app, "left")

        app._request_pause.assert_not_called()

    def test_checked_auto_pause_pauses_after_vote(self):
        app = self.make_app(auto_pause_enabled=True)

        SortView._vote(app, "left")

        app._request_pause.assert_called_once_with(silent=True)

    def test_checked_auto_pause_pauses_after_draw(self):
        app = self.make_app(auto_pause_enabled=True)
        app.session.record_vote.return_value.is_draw = True

        SortView._vote(app, "draw")

        app._request_pause.assert_called_once_with(silent=True)

    def test_draw_highlights_both_tracks_in_yellow(self):
        app = self.make_app(auto_pause_enabled=False)
        app.session.record_vote.return_value.is_draw = True

        SortView._vote(app, "draw")

        self.assertEqual(app._ranking_highlights, {"left": WARN, "right": WARN})

    def test_vote_commits_checkbox_states_for_current_pair(self):
        app = self.make_app(auto_pause_enabled=False)

        SortView._vote(app, "draw")

        app.session.record_vote.assert_called_once_with(
            "draw", removal_marks={"left": True, "right": False}
        )

    def test_publish_warns_when_marked_local_items_cannot_be_removed(self):
        app = object.__new__(SortView)
        app.root = object()
        app.language = "pl"
        app._publish_waiting_for_vote = False
        app._set_controls_locked = Mock()
        app._render_pair = Mock()
        app._render_ranking = Mock()
        app._update_controls = Mock()
        app._set_publish_status = Mock()
        app.session = SimpleNamespace(
            left=None,
            right=None,
            reload=Mock(),
            elo_config=SimpleNamespace(initial_rating=1500.0),
        )
        sync = SimpleNamespace(new_keys=(), removed_keys=(), reactivated_keys=())
        result = SimpleNamespace(
            verified=True,
            total_items=2,
            operations=0,
            removed_count=0,
            unremovable_count=1,
            sync=sync,
            readback_sync=sync,
        )

        with patch("ui.sort_view.showwarning") as showwarning:
            SortView._finish_publish(app, result, error_message=None)

        showwarning.assert_called_once()
        self.assertIn("nadal są oznaczone", showwarning.call_args.args[2])

    def test_publish_error_still_warns_about_marked_local_items(self):
        app = object.__new__(SortView)
        app.root = object()
        app.language = "pl"
        app._publish_local_marked_count = 1
        app._set_controls_locked = Mock()
        app._render_pair = Mock()
        app._render_ranking = Mock()
        app._update_controls = Mock()
        app._set_publish_status = Mock()
        app.session = SimpleNamespace(
            left=None,
            right=None,
            reload=Mock(),
        )

        with patch("ui.sort_view.showwarning") as showwarning:
            SortView._finish_publish(app, result=None, error_message="API error")

        showwarning.assert_called_once()
        self.assertIn("1 oznaczonych", showwarning.call_args.args[2])

    def make_reset_app(self, auto_pause_enabled):
        app = object.__new__(SortView)
        app.root = object()
        app.language = "pl"
        app._publishing = False
        app._playback_active = True
        app.auto_pause_var = _FakeVar(auto_pause_enabled)
        app._request_pause = Mock()
        app._publish_waiting_for_vote = True
        app._ranking_highlights = {}
        app.backup_dir = None
        app.last_vote_var = _FakeVar("")
        app._render_pair = Mock()
        app._render_ranking = Mock()
        app._update_controls = Mock()
        app._set_publish_status = Mock()
        app._set_reset_status = Mock()
        result = SimpleNamespace(
            track_count=2, backup_path=None, rating_mode="default"
        )
        app.session = SimpleNamespace(
            playlist_id="PL",
            left=None,
            right=None,
            elo_config=SimpleNamespace(initial_rating=1500.0),
            repo=SimpleNamespace(get_playlist_rating_mode=lambda _pid: "default"),
            restart=Mock(return_value=result),
        )
        return app

    def test_unchecked_auto_pause_keeps_playback_running_after_reset(self):
        app = self.make_reset_app(auto_pause_enabled=False)
        with patch("ui.sort_view.ask_ok_cancel", return_value=True):
            SortView._reset_ratings(app)

        app.session.restart.assert_called_once()
        app._request_pause.assert_not_called()

    def test_checked_auto_pause_pauses_playback_after_reset(self):
        app = self.make_reset_app(auto_pause_enabled=True)
        with patch("ui.sort_view.ask_ok_cancel", return_value=True):
            SortView._reset_ratings(app)

        app.session.restart.assert_called_once()
        app._request_pause.assert_called_once_with(silent=True)

    def test_auto_pause_preference_defaults_on_and_persists_changes(self):
        settings = {}
        repo = SimpleNamespace(
            get_setting=lambda key, default=None: settings.get(key, default),
            set_setting=lambda key, value: settings.__setitem__(key, value),
        )
        app = object.__new__(SortView)
        app.session = SimpleNamespace(repo=repo)

        self.assertTrue(SortView._load_auto_pause_preference(app))
        settings["auto_pause_after_vote"] = "0"
        self.assertFalse(SortView._load_auto_pause_preference(app))

        app.auto_pause_var = _FakeVar(True)
        SortView._save_auto_pause_preference(app)
        self.assertEqual(settings["auto_pause_after_vote"], "1")
        app.auto_pause_var.set(False)
        SortView._save_auto_pause_preference(app)
        self.assertEqual(settings["auto_pause_after_vote"], "0")


if __name__ == "__main__":
    unittest.main()