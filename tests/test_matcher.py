import random
import unittest

from matcher import PairCandidate, choose_pair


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
