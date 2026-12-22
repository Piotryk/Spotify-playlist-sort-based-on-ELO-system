import unittest
from types import SimpleNamespace

from ui.sort_view import SortView


class _FakeRoot:
    def __init__(self):
        self.bindings = {}

    def protocol(self, *_args):
        pass

    def bind(self, sequence, callback):
        self.bindings[sequence] = callback


class KeyboardShortcutTests(unittest.TestCase):
    def setUp(self):
        self.app = object.__new__(SortView)
        self.app.root = _FakeRoot()
        self.app._on_close = lambda: None
        self.actions = []
        self.app._vote = lambda choice: self.actions.append(("vote", choice))
        self.app._pause = lambda: self.actions.append(("pause",))
        self.app._play = lambda side, position: self.actions.append(
            ("play", side, position)
        )
        self.app._bind_events()

    def test_shortcuts_dispatch_to_the_expected_action(self):
        expected = {
            "<Left>": ("vote", "left"),
            "<Right>": ("vote", "right"),
            "<Down>": ("vote", "draw"),
            "<space>": ("pause",),
            "<Shift-Left>": ("play", "left", 0),
            "<Control-Left>": ("play", "left", 60000),
            "<Shift-Right>": ("play", "right", 0),
            "<Control-Right>": ("play", "right", 60000),
        }

        self.assertEqual(set(self.app.root.bindings), set(expected))
        for key, action in expected.items():
            with self.subTest(key=key):
                self.actions.clear()
                result = self.app.root.bindings[key](object())
                self.assertEqual(self.actions, [action])
                self.assertEqual(result, "break")

    def test_one_minute_shortcut_does_not_play_short_tracks(self):
        self.app._publishing = False
        self.app.playback = object()
        self.app._playback_pending = 0
        self.app.session = SimpleNamespace(
            left=SimpleNamespace(duration_ms=74000, is_local=False, uri="track"),
            right=None,
        )

        SortView._play(self.app, "left", 60000)

        self.assertEqual(self.app._playback_pending, 0)


if __name__ == "__main__":
    unittest.main()