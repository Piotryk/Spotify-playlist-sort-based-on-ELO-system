import unittest

from elo import EloConfig, update_ratings
from models import PlaylistItem, Rating
from repository import Repository
from ui.sort_view import (
    ACCENT,
    LOSS,
    TEXT,
    WARN,
    first_artist,
    fit_title_lines,
    format_elo,
    format_ranking_label,
    ranking_elo_color,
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


def make_track(rating=1500.0, games=0, wins=0, rating_key="K"):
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
    )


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


if __name__ == "__main__":
    unittest.main()
