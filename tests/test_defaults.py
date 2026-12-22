import unittest

import defaults
from elo import EloConfig, update_ratings
from seeding import position_ratings


class DefaultsTest(unittest.TestCase):
    def test_elo_config_uses_shared_defaults(self):
        config = EloConfig()
        self.assertEqual(config.initial_rating, defaults.INITIAL_RATING)
        self.assertEqual(config.min_games, defaults.MIN_GAMES)
        self.assertEqual(config.k_young, defaults.K_YOUNG)
        self.assertEqual(config.k_mid, defaults.K_MID)
        self.assertEqual(config.k_old, defaults.K_OLD)
        self.assertEqual(config.young_until, defaults.YOUNG_UNTIL)
        self.assertEqual(config.mid_until, defaults.MID_UNTIL)

    def test_seeding_clamps_only_at_seed_floor(self):
        ratings = position_ratings(["A", "B", "C", "D", "E"], initial_rating=1.0)
        self.assertEqual(ratings["D"], defaults.SEED_MIN_RATING)
        self.assertEqual(ratings["E"], defaults.SEED_MIN_RATING)

    def test_elo_math_does_not_clamp_ratings(self):
        update = update_ratings(
            0.0,
            0,
            100.0,
            0,
            winner_is_a=False,
            config=EloConfig(),
        )
        self.assertLess(update.rating_a, 0.0)


if __name__ == "__main__":
    unittest.main()
