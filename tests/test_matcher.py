import random
import unittest
from unittest.mock import patch

import defaults
from matcher import (
    BALANCED_MATCHMAKING_METHOD,
    DEFAULT_MATCHMAKING_METHOD,
    KEEP_ONE_MATCHMAKING_METHOD,
    MATCHMAKING_METHODS,
    MINI_TOURNAMENT_METHOD,
    RANDOM_MATCHMAKING_METHOD,
    MatchmakingMethod,
    MatchmakingState,
    PairCandidate,
    choose_pair,
    get_matchmaking_methods,
)


def norm(a, b):
    return (a, b) if a <= b else (b, a)


class MatcherTest(unittest.TestCase):
    def choose(self, candidates, counts=None, seed=123, exclude_pair=None, lookahead=2):
        def provider(pairs):
            if counts is None:
                return {}
            return {pair: counts.get(pair, 0) for pair in pairs}

        return choose_pair(
            candidates,
            pair_count_provider=provider,
            rng=random.Random(seed),
            lookahead=lookahead,
            exclude_pair=exclude_pair,
        )

    def test_all_matchmaking_methods_are_available_and_mini_tournament_is_default(self):
        methods = get_matchmaking_methods()

        self.assertEqual(
            {method.key for method in methods},
            {
                BALANCED_MATCHMAKING_METHOD,
                MINI_TOURNAMENT_METHOD,
                RANDOM_MATCHMAKING_METHOD,
                KEEP_ONE_MATCHMAKING_METHOD,
            },
        )
        self.assertEqual(DEFAULT_MATCHMAKING_METHOD, MINI_TOURNAMENT_METHOD)

    def test_matchmaking_defaults_are_centralized(self):
        self.assertEqual(defaults.MINI_TOURNAMENT_TRACK_COUNT, 10)
        self.assertEqual(defaults.MINI_TOURNAMENT_GAMES, 3)
        self.assertEqual(defaults.KEEP_ONE_PROBABILITY, 1.0)

    def test_registered_method_dispatches_to_its_selector(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1500, 0),
        ]

        def fixed_pair(candidates, **_kwargs):
            return (candidates[1].track_key, candidates[0].track_key)

        method = MatchmakingMethod("test", "Testowa", fixed_pair)
        with patch.dict(MATCHMAKING_METHODS, {"test": method}):
            pair = choose_pair(candidates, method_key="test")

        self.assertEqual(pair, ("B", "A"))

    def test_unknown_matchmaking_method_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Nieznana metoda matchmakingu"):
            choose_pair([], method_key="missing")

    def test_mini_tournament_selects_tracks_with_fewest_games(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1500, 0),
            PairCandidate("C", 1500, 1),
            PairCandidate("D", 1500, 2),
        ]
        state = MatchmakingState()

        with patch("matcher.MINI_TOURNAMENT_TRACK_COUNT", 3):
            pair = choose_pair(
                candidates,
                rng=random.Random(1),
                method_key=MINI_TOURNAMENT_METHOD,
                state=state,
            )

        self.assertEqual(set(pair), {"A", "B"})
        self.assertEqual(state.tournament_track_keys, frozenset({"A", "B", "C"}))

    def test_mini_tournament_randomly_samples_when_minimum_game_pool_is_too_large(self):
        candidates = [PairCandidate(key, 1500, 0) for key in "ABCD"]
        state = MatchmakingState()

        with patch("matcher.MINI_TOURNAMENT_TRACK_COUNT", 2):
            choose_pair(
                candidates,
                rng=random.Random(7),
                method_key=MINI_TOURNAMENT_METHOD,
                state=state,
            )

        self.assertEqual(len(state.tournament_track_keys), 2)
        self.assertTrue(state.tournament_track_keys <= frozenset("ABCD"))

    def test_mini_tournament_uses_all_tracks_when_playlist_is_smaller_than_target(self):
        candidates = [PairCandidate(key, 1500, 0) for key in "ABC"]
        state = MatchmakingState()

        choose_pair(
            candidates,
            rng=random.Random(7),
            method_key=MINI_TOURNAMENT_METHOD,
            state=state,
        )

        self.assertEqual(state.tournament_track_keys, frozenset("ABC"))

    def test_random_method_uses_candidates_without_rating_or_game_filtering(self):
        candidates = [
            PairCandidate("A", 1000, 50),
            PairCandidate("B", 2000, 0),
            PairCandidate("C", 3000, 1),
        ]

        pair = choose_pair(
            candidates,
            rng=random.Random(4),
            method_key=RANDOM_MATCHMAKING_METHOD,
        )

        self.assertEqual(len(pair), 2)
        self.assertTrue(set(pair) <= {"A", "B", "C"})

    def test_keep_one_method_retains_one_previous_track(self):
        candidates = [PairCandidate(key, 1500, 0) for key in "ABCD"]

        pair = choose_pair(
            candidates,
            rng=random.Random(4),
            method_key=KEEP_ONE_MATCHMAKING_METHOD,
            exclude_pair=("A", "B"),
        )

        self.assertEqual(len(set(pair) & {"A", "B"}), 1)
        self.assertNotEqual(set(pair), {"A", "B"})

    def test_keep_one_preserves_retained_tracks_previous_side(self):
        candidates = [PairCandidate(key, 1500, 0) for key in "ABCD"]
        previous_pair = ("A", "B")

        for seed in range(20):
            pair = choose_pair(
                candidates,
                rng=random.Random(seed),
                method_key=KEEP_ONE_MATCHMAKING_METHOD,
                exclude_pair=previous_pair,
            )
            retained_key = next(key for key in pair if key in previous_pair)
            retained_side = previous_pair.index(retained_key)

            self.assertEqual(pair[retained_side], retained_key)

    def test_keep_one_probability_zero_uses_fully_random_selection(self):
        candidates = [PairCandidate(key, 1500, 0) for key in "ABCD"]

        with patch("matcher.KEEP_ONE_PROBABILITY", 0), patch(
            "matcher._choose_random_pair", return_value=("C", "D")
        ) as choose_random:
            pair = choose_pair(
                candidates,
                rng=random.Random(4),
                method_key=KEEP_ONE_MATCHMAKING_METHOD,
                exclude_pair=("A", "B"),
            )

        choose_random.assert_called_once()
        self.assertEqual(pair, ("C", "D"))

    def test_fewer_than_two_candidates(self):
        self.assertIsNone(choose_pair([], rng=random.Random(1)))
        self.assertIsNone(choose_pair([PairCandidate("A", 1500, 0)], rng=random.Random(1)))

    def test_only_minimum_games_pool_is_used(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1500, 5),
            PairCandidate("C", 1500, 0),
        ]
        pair = self.choose(candidates)
        self.assertEqual(set(pair), {"A", "C"})

    def test_single_minimum_game_track_pairs_with_next_level(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1500, 1),
            PairCandidate("C", 1500, 5),
        ]
        pair = self.choose(candidates)
        self.assertEqual(set(pair), {"A", "B"})

    def test_prefers_closest_rating(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1510, 0),
            PairCandidate("C", 1900, 0),
        ]
        pair = self.choose(candidates)
        self.assertEqual(set(pair), {"A", "B"})

    def test_prefers_unplayed_pair_even_if_slightly_farther(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1505, 0),
            PairCandidate("C", 1510, 0),
        ]
        counts = {
            norm("A", "B"): 1,
            norm("B", "C"): 1,
            norm("A", "C"): 0,
        }
        pair = self.choose(candidates, counts=counts, lookahead=2)
        self.assertEqual(set(pair), {"A", "C"})

    def test_repeats_only_when_every_pair_was_played(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1505, 0),
            PairCandidate("C", 1510, 0),
        ]
        counts = {
            norm("A", "B"): 1,
            norm("B", "C"): 3,
            norm("A", "C"): 2,
        }
        pair = self.choose(candidates, counts=counts, lookahead=2)
        self.assertEqual(set(pair), {"A", "B"})

    def test_exclude_pair_avoids_immediate_rematch(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1500, 0),
            PairCandidate("C", 1500, 0),
        ]
        for seed in range(20):
            pair = self.choose(candidates, seed=seed, exclude_pair=("A", "B"))
            self.assertNotEqual(set(pair), {"A", "B"})

    def test_exclude_pair_falls_back_when_only_two_tracks(self):
        candidates = [
            PairCandidate("A", 1500, 0),
            PairCandidate("B", 1500, 0),
        ]
        pair = self.choose(candidates, exclude_pair=("A", "B"))
        self.assertEqual(set(pair), {"A", "B"})

    def test_returns_two_distinct_keys_from_candidates(self):
        candidates = [
            PairCandidate(f"K{i}", 1500 - i * 3, i // 2) for i in range(11)
        ]
        for seed in range(30):
            pair = self.choose(candidates, seed=seed)
            self.assertEqual(len(pair), 2)
            self.assertNotEqual(pair[0], pair[1])
            self.assertTrue({pair[0], pair[1]} <= {c.track_key for c in candidates})

    def test_large_pool_works_and_uses_least_games(self):
        candidates = [
            PairCandidate(f"K{i}", 1500 + (i % 17) * 4, 3 + (i % 3)) for i in range(300)
        ]
        pair = self.choose(candidates, counts={}, seed=7)
        by_key = {c.track_key: c for c in candidates}
        self.assertEqual(len(pair), 2)
        self.assertNotEqual(pair[0], pair[1])
        self.assertTrue(all(by_key[key].games == 3 for key in pair))


if __name__ == "__main__":
    unittest.main()
