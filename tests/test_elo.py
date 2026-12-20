import unittest

from elo import EloConfig, expected_score, k_factor, update_ratings


class EloTest(unittest.TestCase):
    def setUp(self):
        self.config = EloConfig()

    def test_expected_score_equal_ratings(self):
        self.assertAlmostEqual(expected_score(1500, 1500), 0.5)

    def test_expected_score_symmetry(self):
        for a, b in [(1500, 1500), (1600, 1400), (1723.5, 1480.0), (990, 2100)]:
            self.assertAlmostEqual(expected_score(a, b) + expected_score(b, a), 1.0)

    def test_expected_score_higher_rating_is_favored(self):
        self.assertGreater(expected_score(1600, 1500), 0.5)
        self.assertLess(expected_score(1500, 1600), 0.5)

    def test_k_factor_thresholds(self):
        cfg = EloConfig(k_young=40.0, k_mid=20.0, k_old=10.0, young_until=10, mid_until=30)
        self.assertEqual(k_factor(0, cfg), 40.0)
        self.assertEqual(k_factor(9, cfg), 40.0)
        self.assertEqual(k_factor(10, cfg), 20.0)
        self.assertEqual(k_factor(29, cfg), 20.0)
        self.assertEqual(k_factor(30, cfg), 10.0)
        self.assertEqual(k_factor(1000, cfg), 10.0)

    def test_update_equal_ratings_winner_a(self):
        update = update_ratings(1500, 0, 1500, 0, winner_is_a=True, config=self.config)
        self.assertAlmostEqual(update.expected_a, 0.5)
        self.assertAlmostEqual(update.expected_b, 0.5)
        self.assertEqual(update.k_a, 40.0)
        self.assertEqual(update.k_b, 40.0)
        self.assertEqual(update.score_a, 1.0)
        self.assertEqual(update.score_b, 0.0)
        self.assertAlmostEqual(update.rating_a, 1520.0)
        self.assertAlmostEqual(update.rating_b, 1480.0)

    def test_update_equal_ratings_winner_b(self):
        update = update_ratings(1500, 0, 1500, 0, winner_is_a=False, config=self.config)
        self.assertAlmostEqual(update.rating_a, 1480.0)
        self.assertAlmostEqual(update.rating_b, 1520.0)
        self.assertEqual(update.score_a, 0.0)
        self.assertEqual(update.score_b, 1.0)

    def test_update_draw_moves_both_ratings_toward_each_other(self):
        update = update_ratings(1600, 0, 1400, 0, winner_is_a=None, config=self.config)

        self.assertEqual(update.score_a, 0.5)
        self.assertEqual(update.score_b, 0.5)
        self.assertLess(update.rating_a, 1600.0)
        self.assertGreater(update.rating_b, 1400.0)
        self.assertAlmostEqual(update.rating_a + update.rating_b, 3000.0)

    def test_draw_uses_each_player_k_factor(self):
        update = update_ratings(1600, 0, 1400, 35, winner_is_a=None, config=self.config)

        self.assertEqual(update.k_a, 40.0)
        self.assertEqual(update.k_b, 10.0)
        self.assertAlmostEqual(update.rating_a - 1600, 40.0 * (0.5 - update.expected_a))
        self.assertAlmostEqual(update.rating_b - 1400, 10.0 * (0.5 - update.expected_b))

    def test_zero_sum_with_equal_k(self):
        update = update_ratings(1620.0, 3, 1380.0, 3, winner_is_a=True, config=self.config)
        self.assertAlmostEqual(
            update.rating_a + update.rating_b,
            1620.0 + 1380.0,
        )

    def test_upset_gives_more_points_than_favorite_win(self):
        favorite_wins = update_ratings(1600, 0, 1400, 0, winner_is_a=True, config=self.config)
        underdog_wins = update_ratings(1400, 0, 1600, 0, winner_is_a=True, config=self.config)
        favorite_gain = favorite_wins.rating_a - 1600
        underdog_gain = underdog_wins.rating_a - 1400
        self.assertGreater(underdog_gain, favorite_gain)
        self.assertGreater(underdog_gain, 0)
        self.assertLess(favorite_gain, 20)

    def test_each_player_uses_own_k_factor(self):
        update = update_ratings(1500, 0, 1500, 35, winner_is_a=True, config=self.config)
        self.assertEqual(update.k_a, 40.0)
        self.assertEqual(update.k_b, 10.0)
        self.assertAlmostEqual(update.rating_a - 1500, 40.0 * (1.0 - 0.5))
        self.assertAlmostEqual(update.rating_b - 1500, 10.0 * (0.0 - 0.5))


if __name__ == "__main__":
    unittest.main()
