import queue
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from models import PlaylistData, PlaylistItem
from ui.app_controller import AppController
from ui.sort_view import MUTED, WARN, SortView
from ui.translations import playback_error_text


class _FakeWidget:
    def __init__(self):
        self.options = {}
        self.text = None
        self.copy_text = None
        self.value = None

    def configure(self, **kwargs):
        self.options.update(kwargs)

    def cget(self, key):
        return self.options.get(key)

    def set_text(self, text, copy_text=None):
        self.text = text
        self.copy_text = copy_text

    def set(self, value):
        self.value = value


class _FakeLanguageToggle:
    def __init__(self):
        self.enabled = None

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)


def _track(key="T1", uri=None, **overrides):
    values = dict(
        track_key=key,
        track_id=key,
        uri=uri if uri is not None else f"spotify:track:{key}",
        name=f"Song {key}",
        artists="Artist",
        duration_ms=200000,
        is_local=False,
        marked_for_removal=False,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def _card():
    return {
        "title": _FakeWidget(),
        "artist": _FakeWidget(),
        "meta": _FakeWidget(),
        "remove_var": _FakeWidget(),
        "remove_checkbox": _FakeWidget(),
        "button": _FakeWidget(),
        "play0": _FakeWidget(),
        "play1": _FakeWidget(),
    }


class AvailabilityFlowTests(unittest.TestCase):
    def test_controller_playlist_ready_forwards_availability(self):
        controller = object.__new__(AppController)
        controller._playlist_token = 3
        controller._screen = "loading"
        controller._open_sort_app = Mock()

        AppController._handle_playlist_ready(
            controller, 3, "PL1", "Lista", {"T1": False, "T2": True}
        )

        controller._open_sort_app.assert_called_once_with(
            "PL1", "Lista", track_availability={"T1": False, "T2": True}
        )

    def test_controller_playlist_ready_keeps_backward_compatible_call(self):
        controller = object.__new__(AppController)
        controller._playlist_token = 3
        controller._screen = "loading"
        controller._open_sort_app = Mock()

        AppController._handle_playlist_ready(controller, 3, "PL1", "Lista")

        controller._open_sort_app.assert_called_once_with(
            "PL1", "Lista", track_availability=None
        )

    def test_worker_sends_availability_with_playlist_ready(self):
        controller = object.__new__(AppController)
        controller._playlist_token = 1
        controller._queue = queue.Queue()
        items = (
            PlaylistItem(
                "T1#1", 0, "T1", "T1", "spotify:track:T1", "A", "Artist",
                None, 200000, False, False, is_playable=False,
                restriction_reason="market",
            ),
            PlaylistItem(
                "T2#1", 1, "T2", "T2", "spotify:track:T2", "B", "Artist",
                None, 200000, False, False, is_playable=True,
            ),
        )
        controller._sync_playlist = Mock(
            return_value=PlaylistData(
                playlist_id="PL1",
                name="Lista",
                snapshot_id="S",
                items=items,
            )
        )
        controller._format_error = lambda exc, key: str(exc)

        AppController._open_playlist_worker(controller, 1, "PL1", False)

        event = controller._queue.get_nowait()
        self.assertEqual(event[:4], ("playlist_ready", 1, "PL1", "Lista"))
        self.assertEqual(event[4], {"T1": False, "T2": True})

    def test_track_unavailable_only_for_matching_spotify_track(self):
        app = object.__new__(SortView)
        app.track_availability = {"T1": False, "T2": True}

        self.assertTrue(SortView._is_track_unavailable(app, _track("T1")))
        self.assertFalse(SortView._is_track_unavailable(app, _track("T2")))
        self.assertFalse(SortView._is_track_unavailable(app, _track("T3")))
        self.assertFalse(
            SortView._is_track_unavailable(
                app, _track("E1", uri="spotify:episode:E1")
            )
        )
        self.assertFalse(
            SortView._is_track_unavailable(
                app,
                _track("L1", uri="spotify:local:A:B:C:10", is_local=True),
            )
        )

    def test_shortcut_play_for_unavailable_track_is_blocked_with_warning(self):
        app = object.__new__(SortView)
        app._publishing = False
        app.playback = SimpleNamespace(play=Mock())
        app._playback_pending = 0
        app.track_availability = {"T1": False}
        app.session = SimpleNamespace(left=_track("T1"), right=None)
        app._show_unavailable_warning = Mock()

        SortView._play(app, "left", 0)

        app._show_unavailable_warning.assert_called_once_with(auto_warning=True)
        app.playback.play.assert_not_called()
        self.assertEqual(app._playback_pending, 0)

    def test_warning_uses_market_message_in_english_and_polish(self):
        app = object.__new__(SortView)
        app._set_playback_status = Mock()

        for language, expected in (
            ("pl", "Utwór nie jest dostępny w Twoim rynku Spotify"),
            ("en", "This track is not available in your Spotify market"),
        ):
            with self.subTest(language=language):
                app.language = language
                app._set_playback_status.reset_mock()
                SortView._show_unavailable_warning(app, auto_warning=True)
                args, kwargs = app._set_playback_status.call_args
                self.assertIn(expected, args[0])
                self.assertEqual(args[1], WARN)
                self.assertEqual(args[2], ("error", "unavailable", ""))
                self.assertTrue(kwargs["auto_warning"])

    def test_render_card_disables_playback_and_shows_market_warning(self):
        app = object.__new__(SortView)
        app.language = "pl"
        app.playback = object()
        app.track_availability = {"T1": False}
        app.cards = {"left": _card(), "right": _card()}
        app._load_cover = Mock()
        app._fit_title = lambda title: title

        SortView._render_card(app, "left", _track("T1"))

        card = app.cards["left"]
        self.assertEqual(card["play0"].cget("state"), "disabled")
        self.assertEqual(card["play1"].cget("state"), "disabled")
        self.assertIn(
            "Utwór nie jest dostępny w Twoim rynku Spotify",
            card["meta"].cget("text"),
        )
        self.assertEqual(card["meta"].cget("fg"), WARN)

        app.track_availability["T1"] = True
        SortView._render_card(app, "left", _track("T1"))
        self.assertEqual(card["play0"].cget("state"), "normal")
        self.assertEqual(card["play1"].cget("state"), "normal")
        self.assertEqual(card["meta"].cget("text"), "3:20")
        self.assertEqual(card["meta"].cget("fg"), MUTED)

    def test_controls_unlock_keeps_unavailable_playback_disabled(self):
        app = object.__new__(SortView)
        app.playback = object()
        app.session = SimpleNamespace(left=_track("T1"), right=_track("T2"))
        app.track_availability = {"T1": False}
        app.cards = {"left": _card(), "right": _card()}
        app.pause_button = _FakeWidget()
        app.language_toggle = _FakeLanguageToggle()
        app.reset_button = _FakeWidget()
        app.reset_removal_button = _FakeWidget()
        app.draw_button = _FakeWidget()
        app.publish_button = _FakeWidget()
        app._publish_waiting_for_vote = False
        app._update_publish_button = Mock()

        SortView._set_controls_locked(app, False)

        self.assertEqual(
            app.cards["left"]["play0"].cget("state"), "disabled"
        )
        self.assertEqual(
            app.cards["left"]["play1"].cget("state"), "disabled"
        )
        self.assertEqual(
            app.cards["right"]["play0"].cget("state"), "normal"
        )
        self.assertEqual(
            app.cards["right"]["play1"].cget("state"), "normal"
        )

    def test_playback_error_text_has_exact_market_warning(self):
        self.assertIn(
            "Utwór nie jest dostępny w Twoim rynku Spotify",
            playback_error_text("unavailable", "", "pl"),
        )
        self.assertNotIn("PL", playback_error_text("unavailable", "", "pl"))


if __name__ == "__main__":
    unittest.main()
