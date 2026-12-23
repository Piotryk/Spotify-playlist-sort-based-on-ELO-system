import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from matcher import DEFAULT_MATCHMAKING_METHOD
from ui.sort_view import SortView


class _FakeVar:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class MatchmakingUiTests(unittest.TestCase):
    def test_selecting_method_updates_session_and_renders_new_pair(self):
        left = object()
        right = object()
        app = object.__new__(SortView)
        app._publishing = False
        app.matchmaking_var = _FakeVar("Metoda testowa")
        app._matchmaking_label_to_key = {"Metoda testowa": "test"}
        app.session = SimpleNamespace(
            left=left,
            right=right,
            set_matchmaking_method=Mock(return_value=True),
        )
        app._render_pair = Mock()
        app._render_ranking = Mock()

        SortView._on_matchmaking_selected(app)

        app.session.set_matchmaking_method.assert_called_once_with("test")
        app._render_pair.assert_called_once_with(left, right)
        app._render_ranking.assert_called_once_with()

    def test_selection_is_rolled_back_while_publishing(self):
        app = object.__new__(SortView)
        app._publishing = True
        app.language = "pl"
        app.matchmaking_var = _FakeVar("Inna metoda")
        app.session = SimpleNamespace(matchmaking_method=DEFAULT_MATCHMAKING_METHOD)

        SortView._on_matchmaking_selected(app)

        self.assertEqual(app.matchmaking_var.get(), "Mini-turniej (domyślny)")


if __name__ == "__main__":
    unittest.main()