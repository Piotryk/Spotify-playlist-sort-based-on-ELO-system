import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from elo import EloConfig, update_ratings
from models import PlaylistItem, Rating
from repository import Repository
from ui.sort_view import (
    ACCENT,
    LOSS,
    MUTED,
    POSITION_ARROW_DOWN,
    POSITION_ARROW_SAME,
    POSITION_ARROW_UP,
    RANKING_ROW_HEIGHT,
    RANKING_TEXT_X,
    SortView,
    TEXT,
    WARN,
    first_artist,
    fit_title_lines,
    format_elo,
    format_ranking_elo,
    format_ranking_elo_parts,
    format_ranking_label,
    format_ranking_position,
    ranking_elo_color,
    ranking_position_arrow,
    sanitize_title,
)


def make_item(position, track_key, *, occurrence=1, is_duplicate=False, artists="Artysta", name=None):
    return PlaylistItem(
        item_key=f"{track_key}#{occurrence}",
        position=position,
        track_key=track_key,
        track_id=track_key,
        uri=f"spotify:track:{track_key}",
        name=name if name is not None else f"Tytuł {track_key}",
        artists=artists,
        image_url=None,
        duration_ms=200000,
        is_local=False,
        is_duplicate=is_duplicate,
    )


def make_track(
    rating=1500.0,
    games=0,
    wins=0,
    rating_key="K",
    marked_for_removal=False,
):
    return Rating(
        track_key=rating_key,
        track_id=rating_key,
        uri=f"spotify:track:{rating_key}",
        name="Tytuł",
        artists="Artysta",
        image_url=None,
        duration_ms=200000,
        is_local=False,
        rating=rating,
        games=games,
        wins=wins,
        losses=max(0, games - wins),
        marked_for_removal=marked_for_removal,
    )


class RankingRenderTest(unittest.TestCase):
    def test_marked_track_renders_visible_strikethrough(self):
        track = make_track(marked_for_removal=True)
        canvas = Mock()
        canvas.yview.return_value = (0.0, 1.0)
        canvas.winfo_height.return_value = 400
        font = Mock()
        font.measure.side_effect = lambda text: len(text) * 8
        repo = SimpleNamespace(
            get_ranked_tracks=Mock(return_value=[track]),
            get_playlist_rating_mode=Mock(return_value="normal"),
        )
        view = object.__new__(SortView)
        view.ranking_canvas = canvas
        view.ranking_header_canvas = Mock()
        view.language = "pl"
        view._ranking_tracks = []
        view._ranking_copy_rows = []
        view._ranking_selection_start = None
        view._ranking_selection_end = None
        view._ranking_highlights = {}
        view._ranking_photo_items = {}
        view._ranking_font = font
        view._ranking_elo_font = font
        view._ranking_arrow_font = font
        view._small_font = font
        view._mini_photos = {}
        view._mini_placeholder_photo = Mock(return_value=object())
        view._queue_mini_cover = Mock()
        view._update_ranking_scrollregion = Mock()
        view.session = SimpleNamespace(
            repo=repo,
            playlist_id="PL",
            left=None,
            right=None,
            elo_config=SimpleNamespace(initial_rating=1500.0),
        )

        SortView._render_ranking(view)

        canvas.create_line.assert_called_once()
        args, kwargs = canvas.create_line.call_args
        self.assertEqual(args[0], RANKING_TEXT_X)
        self.assertEqual(args[1], RANKING_ROW_HEIGHT // 2)
        self.assertEqual(args[2], RANKING_TEXT_X + font.measure("Artysta - Tytuł"))
        self.assertEqual(args[3], RANKING_ROW_HEIGHT // 2)
        self.assertEqual(kwargs["tags"], ("ranking_strikethrough", "key:K"))


class RepositoryRankingTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repository(":memory:")
        self.addCleanup(self.repo.close)
        self.playlist = "PL"

    def sync(self, items):
        return self.repo.sync_playlist(self.playlist, "Testy", items)

    def ranked_keys(self):
        return [t.track_key for t in self.repo.get_ranked_tracks(self.playlist)]

    def vote(self, left_key, right_key, winner_key):
        left = self.repo.get_track_rating(self.playlist, left_key)
        right = self.repo.get_track_rating(self.playlist, right_key)
        cfg = EloConfig()
        update = update_ratings(
            left.rating,
            left.games,
            right.rating,
            right.games,
            winner_is_a=(winner_key == left_key),
            config=cfg,
        )
        self.repo.record_vote(
            self.playlist,
            left_key,
            right_key,
            winner_key,
            left.rating,
            right.rating,
            update,
        )

    def test_initial_order_follows_playlist_not_track_key(self):
        self.sync([make_item(i, key) for i, key in enumerate(["Z", "A", "M", "B"])])
        self.assertEqual(self.ranked_keys(), ["Z", "A", "M", "B"])
        self.assertTrue(all(t.rating == 1500.0 and t.games == 0 for t in self.repo.get_ranked_tracks(self.playlist)))

    def test_votes_sort_by_rating_then_wins_then_position(self):
        self.sync([make_item(i, key) for i, key in enumerate(["A", "B", "C", "D"])])
        self.vote("A", "B", "B")  # B 1520, A 1480
        self.assertEqual(self.ranked_keys(), ["B", "C", "D", "A"])
        self.vote("C", "D", "D")  # D 1520 (1 win), C 1480
        # B i D maja 1520 i po 1 wygranej -> decyduje pierwotna pozycja (B przed D).
        self.assertEqual(self.ranked_keys(), ["B", "D", "A", "C"])
        # Przy rownym ratingu wygrywa wiecej zwyciestw, nawet z dalsza pozycja.
        with self.repo.conn:
            self.repo.conn.execute(
                "UPDATE ratings SET wins = 2 WHERE playlist_id = ? AND track_key = 'D'",
                (self.playlist,),
            )
            self.repo.conn.execute(
                "UPDATE ratings SET wins = 1 WHERE playlist_id = ? AND track_key = 'B'",
                (self.playlist,),
            )
        self.assertEqual(self.ranked_keys(), ["D", "B", "A", "C"])

    def test_ranking_excludes_removed_and_deduplicates_occurrences(self):
        self.sync(
            [
                make_item(0, "A"),
                make_item(1, "B"),
                make_item(2, "A", occurrence=2, is_duplicate=True),
                make_item(3, "C"),
            ]
        )
        self.assertEqual(self.ranked_keys(), ["A", "B", "C"])
        self.sync([make_item(0, "C"), make_item(1, "B")])
        self.assertEqual(self.ranked_keys(), ["C", "B"])

    def test_reset_restores_playlist_order_and_defaults(self):
        self.sync([make_item(i, key) for i, key in enumerate(["Z", "A", "M"])])
        self.vote("Z", "A", "A")
        self.assertEqual(self.ranked_keys(), ["A", "M", "Z"])
        self.repo.reset_ratings(self.playlist, 1500.0)
        rows = self.repo.get_ranked_tracks(self.playlist)
        self.assertEqual([t.track_key for t in rows], ["Z", "A", "M"])
        self.assertTrue(all(t.rating == 1500.0 and t.games == 0 and t.wins == 0 for t in rows))


class RankingDisplayHelpersTest(unittest.TestCase):
    def test_label_uses_artist_then_title_with_fallbacks(self):
        track = make_track()
        self.assertEqual(format_ranking_label(track), "Artysta - Tytuł")
        track = Rating(
            **{**make_track().__dict__, "artists": "", "name": "  Tytuł  \n z  spacjami "}
        )
        self.assertEqual(format_ranking_label(track), "Nieznany artysta - Tytuł z spacjami")
        track = Rating(**{**make_track().__dict__, "artists": "  Artysta\tX ", "name": "   "})
        self.assertEqual(format_ranking_label(track), "Artysta X - —")

    def test_label_uses_first_artist_and_sanitized_title_only_for_display(self):
        track = Rating(
            **{
                **make_track().__dict__,
                "artists": "Artysta A, Artysta B",
                "name": "Tytuł (Radio Edit) - Live",
            }
        )
        self.assertEqual(format_ranking_label(track), "Artysta A - Tytuł - Live")
        # Domena nie zmienia danych wejsciowych.
        self.assertEqual(track.artists, "Artysta A, Artysta B")
        self.assertEqual(track.name, "Tytuł (Radio Edit) - Live")

    def test_first_artist_helper(self):
        self.assertEqual(first_artist("Artysta A, Artysta B"), "Artysta A")
        self.assertEqual(first_artist("  Artysta\tX "), "Artysta X")
        self.assertEqual(first_artist(""), "Nieznany artysta")
        self.assertEqual(first_artist(None), "Nieznany artysta")

    def test_sanitize_title_removes_matching_segments(self):
        cases = {
            "Piosenka (Radio Edit)": "Piosenka",
            "Piosenka (feat. Ktoś)": "Piosenka",
            "Piosenka - Remix": "Piosenka",
            "Piosenka – 2011 Remaster": "Piosenka",
            "Piosenka — wersja Version": "Piosenka",
            "Piosenka - Radio Mix": "Piosenka",
            "Piosenka (Radio Edit) - Live": "Piosenka - Live",
            "Piosenka - Remix (Live)": "Piosenka",
            "Piosenka - (Remastered)": "Piosenka",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(sanitize_title(raw), expected)

    def test_sanitize_title_keeps_unmatched_or_entire_title(self):
        for raw in (
            "Piosenka (Live)",
            "Piosenka - Live",
            "Piosenka - Wersja koncertowa",
            "Piosenka (Feathers)",
            "Piosenka - Credit",
            "Piosenka - Conversion",
        ):
            with self.subTest(raw=raw):
                self.assertEqual(sanitize_title(raw), raw)
        self.assertEqual(sanitize_title("(Remix)"), "(Remix)")
        self.assertEqual(sanitize_title(""), "")

    def test_elo_format_is_integer(self):
        self.assertEqual(format_elo(1500), "1500")
        self.assertEqual(format_elo(1520.0), "1520")
        self.assertEqual(format_elo(1480.04), "1480")
        self.assertEqual(format_elo(1480.6), "1481")
        self.assertEqual(format_elo(-0.4), "0")
        self.assertEqual(format_elo(-12.6), "-13")

    def test_ranking_elo_includes_comparison_count(self):
        self.assertEqual(format_ranking_elo(make_track(1520.0, games=1)), "1520 (1)")
        self.assertEqual(format_ranking_elo(make_track(1500.0, games=0)), "1500 (0)")

    def test_ranking_elo_and_game_count_are_formatted_separately(self):
        self.assertEqual(
            format_ranking_elo_parts(make_track(1520.0, games=1)),
            ("1520", "(1)"),
        )

    def test_elo_colors_default_neutral_and_highlights(self):
        default = make_track(1500.0, games=0)
        changed = make_track(1520.0, games=1, wins=1)
        self.assertEqual(ranking_elo_color(default, 1500.0), WARN)
        self.assertEqual(ranking_elo_color(changed, 1500.0), TEXT)
        # Utwor z gra, ktory wrocil do 1500, nie jest juz defaultowy.
        self.assertEqual(ranking_elo_color(make_track(1500.0, games=3), 1500.0), TEXT)
        # Kolory z ostatniego porownania maja pierwszenstwo i znikaja po zmianie slownika.
        self.assertEqual(
            ranking_elo_color(default, 1500.0, ACCENT),
            ACCENT,
        )
        self.assertEqual(
            ranking_elo_color(changed, 1500.0, LOSS),
            LOSS,
        )
        # Inny rating startowy tez jest traktowany jako default.
        self.assertEqual(ranking_elo_color(make_track(1600.0, games=0), 1600.0), WARN)
        self.assertEqual(ranking_elo_color(make_track(1500.0, games=0), 1600.0), TEXT)

    def test_long_ranking_label_fits_one_line_with_ellipsis(self):
        def measure(text):
            return len(text) * 10

        text = "Bardzo długi artysta - Bardzo długi tytuł utworu"
        fitted = fit_title_lines(text, 100, measure, max_lines=1, ellipsis="…")
        self.assertNotIn("\n", fitted)
        self.assertLessEqual(measure(fitted), 100)
        self.assertTrue(fitted.endswith("…"))
        self.assertTrue(fitted.startswith("Bardzo"))

    def test_ranking_position_is_right_aligned_for_four_digits(self):
        self.assertEqual(format_ranking_position(9), "   9")
        self.assertEqual(format_ranking_position(10), "  10")
        self.assertEqual(format_ranking_position(999), " 999")
        self.assertEqual(format_ranking_position(1234), "1234")
        # Szersze niz 4 cyfry nie sa ucinane.
        self.assertEqual(format_ranking_position(12345), "12345")

    def test_ranking_position_arrow_direction_and_colors(self):
        self.assertEqual(ranking_position_arrow(1, 3), (POSITION_ARROW_UP, ACCENT))
        self.assertEqual(
            ranking_position_arrow(5, 2), (POSITION_ARROW_DOWN, LOSS)
        )
        self.assertEqual(
            ranking_position_arrow(2, 2), (POSITION_ARROW_SAME, MUTED)
        )
        self.assertEqual(
            ranking_position_arrow(2, None), (POSITION_ARROW_SAME, MUTED)
        )


class RankingStartPositionsTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repository(":memory:")
        self.addCleanup(self.repo.close)
        self.playlist = "PL"
        self.items = []

    def sync(self, keys):
        self.items = [make_item(i, key) for i, key in enumerate(keys)]
        return self.repo.sync_playlist(self.playlist, "Testy", self.items)

    def vote(self, left_key, right_key, winner_key):
        left = self.repo.get_track_rating(self.playlist, left_key)
        right = self.repo.get_track_rating(self.playlist, right_key)
        update = update_ratings(
            left.rating,
            left.games,
            right.rating,
            right.games,
            winner_is_a=(winner_key == left_key),
            config=EloConfig(),
        )
        self.repo.record_vote(
            self.playlist,
            left_key,
            right_key,
            winner_key,
            left.rating,
            right.rating,
            update,
        )

    def test_presorted_start_positions_are_captured_and_stable_after_votes(self):
        self.repo.sync_playlist(
            self.playlist,
            "Testy",
            [
                make_item(0, "A"),
                make_item(1, "B"),
                make_item(2, "A", occurrence=2, is_duplicate=True),
                make_item(3, "C"),
                make_item(4, "D"),
            ],
        )
        self.repo.initialize_playlist_ratings(self.playlist, presorted=True)
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"A": 1, "B": 2, "C": 3, "D": 4},
        )
        self.assertEqual(
            [t.track_key for t in self.repo.get_ranked_tracks(self.playlist)],
            ["A", "B", "C", "D"],
        )

        self.vote("A", "B", "B")
        self.assertEqual(
            [t.track_key for t in self.repo.get_ranked_tracks(self.playlist)],
            ["B", "C", "D", "A"],
        )
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"A": 1, "B": 2, "C": 3, "D": 4},
        )

    def test_sync_after_publish_does_not_move_baseline_and_appends_new_tracks(self):
        self.sync(["A", "B", "C", "D"])
        self.repo.initialize_playlist_ratings(self.playlist, presorted=True)

        # Publikacja zamienia kolejnosc na Spotify i sync ja zapisuje.
        self.sync(["D", "C", "B", "A"])
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"A": 1, "B": 2, "C": 3, "D": 4},
        )

        # Nowy utwor trafia na koniec kolejnosci startowej.
        self.sync(["D", "E", "C", "B", "A"])
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"A": 1, "B": 2, "C": 3, "D": 4, "E": 5},
        )

        # Usuniecie B nie przesuwa sztucznie pozostalych.
        session_keys = ["E", "D", "C", "A"]
        self.sync(session_keys)
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"A": 1, "C": 2, "D": 3, "E": 4},
        )

    def test_reset_in_presorted_mode_refreshes_start_positions(self):
        self.sync(["A", "B", "C", "D"])
        self.repo.initialize_playlist_ratings(self.playlist, presorted=True)
        self.sync(["D", "C", "B", "A"])
        self.vote("D", "C", "C")

        self.repo.reset_ratings(self.playlist)
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"D": 1, "C": 2, "B": 3, "A": 4},
        )

    def test_existing_presorted_playlist_without_snapshot_uses_and_persists_order(self):
        self.sync(["A", "B", "C"])
        self.repo.initialize_playlist_ratings(self.playlist, presorted=True)
        self.repo.conn.execute(
            "DELETE FROM settings WHERE key = ?",
            ("presorted_start_order:" + self.playlist,),
        )
        self.repo.conn.commit()

        # Brak zapisanej migawki (starsza baza) -> biezaca kolejnosc playlisty;
        # pierwszy odczyt utrwala ja, wiec publikacja jej nie zmienia.
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"A": 1, "B": 2, "C": 3},
        )
        self.sync(["C", "A", "B"])
        self.assertEqual(
            self.repo.get_ranking_start_positions(self.playlist),
            {"A": 1, "B": 2, "C": 3},
        )


if __name__ == "__main__":
    unittest.main()
